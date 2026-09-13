"""Build the optional landmark arena privately and save physical evidence."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "landmark-body"


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _contact_drop(runtime, config) -> dict:
    """Relocate the isolated fly above the cylinder and observe native contact."""
    import mujoco
    import numpy as np

    sim = runtime._sim
    model = sim.mj_model
    data = sim.mj_data
    landmark_id = runtime._landmark_geometry["geom_id"]
    free_joints = np.flatnonzero(model.jnt_type == mujoco.mjtJoint.mjJNT_FREE)
    if free_joints.size != 1:
        return {
            "method": "relocated_fly_drop",
            "performed": False,
            "reason": f"Expected one free joint, found {int(free_joints.size)}.",
            "contact_observed": False,
        }
    free_joint = int(free_joints[0])
    qpos_address = int(model.jnt_qposadr[free_joint])
    dof_address = int(model.jnt_dofadr[free_joint])
    thorax_before = data.xpos[runtime._reader.thorax_id].copy()
    desired_thorax = np.asarray(
        [
            config.center_xyz_mm[0],
            config.center_xyz_mm[1],
            config.center_xyz_mm[2] + config.height_mm / 2.0 + 1.2,
        ],
        dtype=float,
    )
    data.qpos[qpos_address : qpos_address + 3] += desired_thorax - thorax_before
    data.qvel[dof_address : dof_address + 6] = 0.0
    runtime._reader.apply(
        runtime._preprogrammed.default_pose, np.ones(6, dtype=bool)
    )
    mujoco.mj_forward(model, data)
    start_time = float(data.time)
    contact_observed = False
    first_contact_s = None
    max_force = 0.0
    contact_counterparts: set[str] = set()
    probe_steps = round(0.25 / float(sim.timestep))
    wrench = np.zeros(6, dtype=float)
    for _ in range(probe_steps):
        runtime._reader.apply(
            runtime._preprogrammed.default_pose, np.ones(6, dtype=bool)
        )
        sim.step()
        for contact_id in range(data.ncon):
            contact = data.contact[contact_id]
            geom1 = int(contact.geom1)
            geom2 = int(contact.geom2)
            if landmark_id not in (geom1, geom2):
                continue
            other = geom2 if geom1 == landmark_id else geom1
            contact_observed = True
            if first_contact_s is None:
                first_contact_s = float(data.time - start_time)
            name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, other)
            contact_counterparts.add(name or f"geom_{other}")
            mujoco.mj_contactForce(model, data, contact_id, wrench)
            max_force = max(max_force, float(np.linalg.norm(wrench[:3])))
    return {
        "method": "relocated_fly_drop",
        "performed": True,
        "purpose": "Collision capability only; this altered starting pose is not a behavior trial.",
        "duration_s": probe_steps * float(sim.timestep),
        "desired_thorax_start_xyz_mm": [float(value) for value in desired_thorax],
        "contact_observed": contact_observed,
        "first_contact_time_s": first_contact_s,
        "max_contact_force_model_units": max_force,
        "contact_counterpart_geoms": sorted(contact_counterparts),
        "finite_force": math.isfinite(max_force),
    }


def main() -> None:
    import importlib.metadata

    from flybrain.landmark import LandmarkConfig
    from flybrain.runtime import FlyRuntime

    config = LandmarkConfig(id="beacon")
    run_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + f"-{time.time_ns() % 1_000_000_000:09d}Z"
    output = OUTPUT_ROOT / run_id
    output.mkdir(parents=True, exist_ok=False)
    runtime = FlyRuntime(landmark=config)
    try:
        runtime._initialize()
        state = runtime.get_state()
        close_frame, close_id = runtime.get_frame_snapshot()
        overview_frame, overview_id = runtime.get_arena_frame_snapshot()
        if close_frame is None or overview_frame is None:
            raise RuntimeError("Both landmark render views must be available after initialization.")
        (output / "body-close.jpg").write_bytes(close_frame)
        (output / "arena-overview.jpg").write_bytes(overview_frame)
        (output / "state.json").write_text(
            json.dumps(state, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
        contact = _contact_drop(runtime, config)
        geometry = state["environment"]["geometry"]
        manifest = {
            "schema": "flybrain.landmark_body.evidence.v1",
            "run_id": run_id,
            "status": "completed",
            "configuration": config.to_record(),
            "environment": state["environment"],
            "rendering": {
                "close_frame": "body-close.jpg",
                "close_frame_id": close_id,
                "arena_frame": "arena-overview.jpg",
                "arena_frame_id": overview_id,
                "same_publication_interval": close_id == overview_id,
            },
            "compiled_validation": {
                "geometry_matches_config": geometry["verified_matches_config"],
                "explicit_contact_pair_count": geometry[
                    "explicit_fly_contact_pair_count"
                ],
                "native_contact_capable": geometry["native_contact_capable"],
                "sensor_config_matches_geometry": (
                    state["environment"]["landmark"]["config"]
                    == config.to_record()
                    and geometry["center_xyz_mm"] == list(config.center_xyz_mm)
                    and geometry["radius_mm"] == config.radius_mm
                    and geometry["height_mm"] == config.height_mm
                ),
                "native_timestep_s": float(runtime._sim.timestep),
                "pose_source": "MuJoCo thorax xpos/xmat after FlyGym warmup",
            },
            "contact_probe": contact,
            "versions": {
                "flygym": importlib.metadata.version("flygym"),
                "mujoco": importlib.metadata.version("mujoco"),
            },
            "source_sha256": {
                "runtime": _hash(PROJECT_ROOT / "flybrain" / "runtime.py"),
                "landmark_contract": _hash(PROJECT_ROOT / "flybrain" / "landmark.py"),
                "probe": _hash(Path(__file__).resolve()),
            },
            "claim_boundary": "Compiled geometry, rendering, and collision check only; no visual calibration, reward, learning, or orientation behavior claim.",
        }
        if not all(
            [
                manifest["compiled_validation"]["geometry_matches_config"],
                manifest["compiled_validation"]["sensor_config_matches_geometry"],
                manifest["compiled_validation"]["native_contact_capable"],
                math.isclose(
                    manifest["compiled_validation"]["native_timestep_s"],
                    0.0001,
                    rel_tol=0.0,
                    abs_tol=1e-15,
                ),
            ]
        ):
            raise RuntimeError("Landmark geometry, sensor, contact-pair, or timing validation failed.")
        (output / "manifest.json").write_text(
            json.dumps(manifest, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        print(output)
    finally:
        if runtime._renderer is not None:
            runtime._renderer.close()


if __name__ == "__main__":
    main()
