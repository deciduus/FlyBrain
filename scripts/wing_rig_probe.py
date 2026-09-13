"""Compile and measure FlyGym's experimental FlyBody wing rig.

This probe is deliberately independent of the live FlyBrain services.  It builds a
tethered model, runs three short fresh-reset trials, renders the actual MuJoCo
geometry, and exports the compiled scene in a Blender-friendly JSON form.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_ROOT = ROOT / "outputs" / "wing-rig"
CACHE_ROOT = ROOT / ".runtime" / "cache"
FLYGYM_CACHE = CACHE_ROOT / "flygym-assets"
MPL_CACHE = CACHE_ROOT / "matplotlib-wing-rig"
TRIAL_DURATION_S = 0.020
PITCH_DELTA_RAD = 0.15
SPAWN_POSITION_MM = (0.0, 0.0, 3.0)


def _jsonable(value: Any) -> Any:
    """Convert numpy-like scalars and arrays to strict JSON values."""
    if hasattr(value, "tolist"):
        value = value.tolist()
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Non-finite value cannot be serialized: {value!r}")
        return value
    if isinstance(value, (str, int, bool)) or value is None:
        return value
    if hasattr(value, "item"):
        return _jsonable(value.item())
    return str(value)


def _write_json(path: Path, payload: Any, *, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as stream:
        if compact:
            json.dump(_jsonable(payload), stream, allow_nan=False, separators=(",", ":"))
        else:
            json.dump(_jsonable(payload), stream, allow_nan=False, indent=2)
            stream.write("\n")
    temp.replace(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _name(mujoco: Any, model: Any, kind: Any, index: int) -> str | None:
    return mujoco.mj_id2name(model, kind, index)


def _quat_from_mat(mujoco: Any, matrix: Any) -> list[float]:
    import numpy as np

    quat = np.empty(4, dtype=np.float64)
    mujoco.mju_mat2Quat(quat, matrix.reshape(9))
    return quat.tolist()


def _make_attempt_dir(output_root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    attempt = output_root / f"{stamp}-{uuid.uuid4().hex[:8]}"
    attempt.mkdir(parents=True, exist_ok=False)
    return attempt


def _build_model() -> dict[str, Any]:
    # Imports stay inside the run path so merely inspecting this script does not
    # trigger native libraries or the one-time asset download.
    import mujoco
    import numpy as np
    from flygym import Simulation
    from flygym.compose import (
        ActuatorType,
        FlyBody,
        KinematicPosePreset,
        TetheredWorld,
    )
    from flygym.flybody import (
        FlyBodyAxisOrder,
        FlyBodyJointPreset,
        FlyBodySkeleton,
    )
    from flygym.utils.math import Rotation3D

    fly = FlyBody()
    fly.colorize()
    skeleton = FlyBodySkeleton(
        joint_preset=FlyBodyJointPreset.ALL_BIOLOGICAL,
        axis_order=FlyBodyAxisOrder.YAW_ROLL_PITCH,
    )
    fly.add_joints(skeleton, neutral_pose=KinematicPosePreset.FLYBODY_NEUTRAL)
    wing_dofs = [dof for dof in skeleton.iter_jointdofs() if dof.child.is_wing()]
    if len(wing_dofs) != 6:
        raise RuntimeError(f"Expected six biological wing DOFs, found {len(wing_dofs)}")
    fly.add_actuators(
        wing_dofs,
        ActuatorType.POSITION,
        neutral_input=KinematicPosePreset.FLYBODY_NEUTRAL,
    )
    world = TetheredWorld()
    world.add_fly(
        fly,
        SPAWN_POSITION_MM,
        Rotation3D("quat", (1.0, 0.0, 0.0, 0.0)),
    )
    simulation = Simulation(world)
    model, data = simulation.mj_model, simulation.mj_data
    mujoco.mj_forward(model, data)

    wing_joint_ids = []
    for joint_id in range(model.njnt):
        joint_name = _name(mujoco, model, mujoco.mjtObj.mjOBJ_JOINT, joint_id) or ""
        if "/c_thorax-" in joint_name and "_wing-" in joint_name:
            wing_joint_ids.append(joint_id)
    wing_actuator_ids = []
    for actuator_id in range(model.nu):
        actuator_name = (
            _name(mujoco, model, mujoco.mjtObj.mjOBJ_ACTUATOR, actuator_id) or ""
        )
        if "_wing-" in actuator_name:
            wing_actuator_ids.append(actuator_id)

    if len(wing_joint_ids) != 6 or len(wing_actuator_ids) != 6:
        raise RuntimeError(
            "Compiled wing mapping mismatch: "
            f"{len(wing_joint_ids)} joints, {len(wing_actuator_ids)} actuators"
        )
    if any(model.jnt_type[j] != mujoco.mjtJoint.mjJNT_HINGE for j in wing_joint_ids):
        raise RuntimeError("All six wing DOFs must compile as hinge joints")

    return {
        "mujoco": mujoco,
        "np": np,
        "fly": fly,
        "simulation": simulation,
        "model": model,
        "data": data,
        "wing_joint_ids": wing_joint_ids,
        "wing_actuator_ids": wing_actuator_ids,
    }


def _joint_record(ctx: dict[str, Any], joint_id: int) -> dict[str, Any]:
    mujoco, model, data = ctx["mujoco"], ctx["model"], ctx["data"]
    qpos_adr = int(model.jnt_qposadr[joint_id])
    dof_adr = int(model.jnt_dofadr[joint_id])
    return {
        "id": joint_id,
        "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_JOINT, joint_id),
        "body_id": int(model.jnt_bodyid[joint_id]),
        "body_name": _name(
            mujoco, model, mujoco.mjtObj.mjOBJ_BODY, int(model.jnt_bodyid[joint_id])
        ),
        "type": "hinge",
        "qpos_address": qpos_adr,
        "dof_address": dof_adr,
        "position_body_frame_mm": model.jnt_pos[joint_id].tolist(),
        "axis_body_frame_unit": model.jnt_axis[joint_id].tolist(),
        "world_anchor_mm": data.xanchor[joint_id].tolist(),
        "world_axis_unit": data.xaxis[joint_id].tolist(),
        "range_rad": model.jnt_range[joint_id].tolist(),
        "limited": bool(model.jnt_limited[joint_id]),
        "spring_reference_rad": float(model.qpos_spring[qpos_adr]),
        "stiffness_raw_model_units": float(model.jnt_stiffness[joint_id]),
        "damping_raw_model_units": float(model.dof_damping[dof_adr]),
        "armature_raw_model_units": float(model.dof_armature[dof_adr]),
        "qpos_rad": float(data.qpos[qpos_adr]),
        "qvel_rad_s": float(data.qvel[dof_adr]),
    }


def _actuator_record(ctx: dict[str, Any], actuator_id: int) -> dict[str, Any]:
    mujoco, model, data = ctx["mujoco"], ctx["model"], ctx["data"]
    return {
        "id": actuator_id,
        "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_ACTUATOR, actuator_id),
        "transmission_id": int(model.actuator_trnid[actuator_id, 0]),
        "control_range_rad": model.actuator_ctrlrange[actuator_id].tolist(),
        "control_limited": bool(model.actuator_ctrllimited[actuator_id]),
        "force_range_raw_model_units": model.actuator_forcerange[actuator_id].tolist(),
        "force_limited": bool(model.actuator_forcelimited[actuator_id]),
        "gain_parameter_0": float(model.actuator_gainprm[actuator_id, 0]),
        "bias_parameters_0_2": model.actuator_biasprm[actuator_id, :3].tolist(),
        "control_rad": float(data.ctrl[actuator_id]),
    }


def _wing_body_records(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    mujoco, model, data = ctx["mujoco"], ctx["model"], ctx["data"]
    records = []
    for body_id in range(1, model.nbody):
        body_name = _name(mujoco, model, mujoco.mjtObj.mjOBJ_BODY, body_id) or ""
        if body_name.endswith("/l_wing") or body_name.endswith("/r_wing"):
            records.append(
                {
                    "id": body_id,
                    "name": body_name,
                    "mass_raw_model_units": float(model.body_mass[body_id]),
                    "inertia_diagonal_raw_model_units": model.body_inertia[
                        body_id
                    ].tolist(),
                    "inertial_position_body_frame_mm": model.body_ipos[
                        body_id
                    ].tolist(),
                    "world_position_mm": data.xpos[body_id].tolist(),
                    "world_quaternion_wxyz": data.xquat[body_id].tolist(),
                }
            )
    return records


def _wing_geom_records(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    mujoco, model = ctx["mujoco"], ctx["model"]
    wing_body_ids = {record["id"] for record in _wing_body_records(ctx)}
    records = []
    for geom_id in range(model.ngeom):
        if int(model.geom_bodyid[geom_id]) not in wing_body_ids:
            continue
        material_id = int(model.geom_matid[geom_id])
        records.append(
            {
                "id": geom_id,
                "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_GEOM, geom_id),
                "body_id": int(model.geom_bodyid[geom_id]),
                "type_id": int(model.geom_type[geom_id]),
                "mesh_id": int(model.geom_dataid[geom_id]),
                "contype": int(model.geom_contype[geom_id]),
                "conaffinity": int(model.geom_conaffinity[geom_id]),
                "condim": int(model.geom_condim[geom_id]),
                "group": int(model.geom_group[geom_id]),
                "friction": model.geom_friction[geom_id].tolist(),
                "fluid_parameters": model.geom_fluid[geom_id].tolist()
                if hasattr(model, "geom_fluid")
                else None,
                "rgba": model.geom_rgba[geom_id].tolist(),
                "material_id": material_id,
                "material_name": _name(
                    mujoco, model, mujoco.mjtObj.mjOBJ_MATERIAL, material_id
                )
                if material_id >= 0
                else None,
                "material_rgba": model.mat_rgba[material_id].tolist()
                if material_id >= 0
                else None,
            }
        )
    return records


def _state(ctx: dict[str, Any]) -> dict[str, Any]:
    model, data = ctx["model"], ctx["data"]
    joints = [_joint_record(ctx, joint_id) for joint_id in ctx["wing_joint_ids"]]
    return {
        "time_s": float(data.time),
        "joint_position_rad": {record["name"]: record["qpos_rad"] for record in joints},
        "joint_velocity_rad_s": {
            record["name"]: record["qvel_rad_s"] for record in joints
        },
        "actuator_control_rad": {
            _name(ctx["mujoco"], model, ctx["mujoco"].mjtObj.mjOBJ_ACTUATOR, aid): float(
                data.ctrl[aid]
            )
            for aid in ctx["wing_actuator_ids"]
        },
        "wing_body_world": _wing_body_records(ctx),
        "contact_count": int(data.ncon),
    }


def _reset(ctx: dict[str, Any]) -> None:
    ctx["simulation"].reset()
    ctx["mujoco"].mj_forward(ctx["model"], ctx["data"])


def _run_trial(ctx: dict[str, Any], label: str, pitch_delta: float) -> dict[str, Any]:
    import numpy as np

    mujoco, model, data = ctx["mujoco"], ctx["model"], ctx["data"]
    _reset(ctx)
    neutral_control = data.ctrl[ctx["wing_actuator_ids"]].copy()
    targets = neutral_control.copy()
    for offset, actuator_id in enumerate(ctx["wing_actuator_ids"]):
        name = _name(mujoco, model, mujoco.mjtObj.mjOBJ_ACTUATOR, actuator_id) or ""
        if "-pitch-position" in name:
            targets[offset] = np.clip(
                targets[offset] + pitch_delta,
                model.actuator_ctrlrange[actuator_id, 0],
                model.actuator_ctrlrange[actuator_id, 1],
            )
    data.ctrl[ctx["wing_actuator_ids"]] = targets
    mujoco.mj_forward(model, data)
    initial = _state(ctx)
    steps = int(round(TRIAL_DURATION_S / float(model.opt.timestep)))
    peak_abs_force = np.zeros(len(ctx["wing_actuator_ids"]), dtype=np.float64)
    peak_contacts = int(data.ncon)
    peak_fluid_force_norm = 0.0
    started = time.perf_counter()
    for _ in range(steps):
        # MuJoCo's normal step computes controls, passive forces, constraints, and
        # integrates one unmodified native 0.1 ms model step.
        mujoco.mj_step(model, data)
        peak_abs_force = np.maximum(
            peak_abs_force, np.abs(data.actuator_force[ctx["wing_actuator_ids"]])
        )
        peak_contacts = max(peak_contacts, int(data.ncon))
        if hasattr(data, "qfrc_fluid"):
            peak_fluid_force_norm = max(
                peak_fluid_force_norm, float(np.linalg.norm(data.qfrc_fluid))
            )
    wall_s = time.perf_counter() - started
    final = _state(ctx)
    initial_positions = initial["joint_position_rad"]
    final_positions = final["joint_position_rad"]
    deltas = {
        name: final_positions[name] - initial_positions[name]
        for name in initial_positions
    }
    return {
        "label": label,
        "duration_s": TRIAL_DURATION_S,
        "steps": steps,
        "pitch_target_delta_rad": pitch_delta,
        "initial": initial,
        "final": final,
        "joint_delta_rad": deltas,
        "peak_abs_wing_actuator_scalar_raw_model_units": {
            _name(mujoco, model, mujoco.mjtObj.mjOBJ_ACTUATOR, aid): float(force)
            for aid, force in zip(ctx["wing_actuator_ids"], peak_abs_force, strict=True)
        },
        "max_contact_count": peak_contacts,
        "peak_all_dof_generalized_fluid_load_l2_raw_model_units": peak_fluid_force_norm
        if hasattr(data, "qfrc_fluid")
        else None,
        "wall_time_s": wall_s,
        "physics_steps_per_wall_second": steps / wall_s,
    }


def _render(ctx: dict[str, Any], path: Path, view: str) -> dict[str, Any]:
    import mujoco
    import numpy as np
    from PIL import Image

    model, data = ctx["model"], ctx["data"]
    camera = mujoco.MjvCamera()
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.lookat[:] = (0.0, 0.0, 3.0)
    camera.distance = 8.0
    if view == "front":
        camera.azimuth = 180.0
        camera.elevation = -6.0
    elif view == "side":
        camera.azimuth = 90.0
        camera.elevation = -6.0
    elif view == "top":
        camera.azimuth = 90.0
        camera.elevation = -89.0
    else:
        raise ValueError(f"Unknown view {view!r}")
    renderer = mujoco.Renderer(model, height=720, width=960)
    try:
        renderer.update_scene(data, camera=camera)
        pixels = renderer.render()
    finally:
        renderer.close()
    Image.fromarray(pixels).save(path)
    return {
        "path": path.name,
        "view": view,
        "width": int(pixels.shape[1]),
        "height": int(pixels.shape[0]),
        "pixel_mean": float(np.mean(pixels)),
        "pixel_std": float(np.std(pixels)),
        "sha256": _sha256(path),
    }


def _material_record(mujoco: Any, model: Any, material_id: int) -> dict[str, Any]:
    return {
        "id": material_id,
        "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_MATERIAL, material_id),
        "rgba": model.mat_rgba[material_id].tolist(),
        "specular": float(model.mat_specular[material_id]),
        "shininess": float(model.mat_shininess[material_id]),
        "reflectance": float(model.mat_reflectance[material_id]),
        "emission": float(model.mat_emission[material_id]),
    }


def _export_blender(ctx: dict[str, Any], attempt: Path) -> dict[str, Any]:
    from flygym.compose.fly.flybody import FLYBODY_FULLSIZE_MESH_DIR

    mujoco, model, data = ctx["mujoco"], ctx["model"], ctx["data"]
    _reset(ctx)

    meshes: dict[str, Any] = {}
    for mesh_id in range(model.nmesh):
        vert_start = int(model.mesh_vertadr[mesh_id])
        vert_count = int(model.mesh_vertnum[mesh_id])
        face_start = int(model.mesh_faceadr[mesh_id])
        face_count = int(model.mesh_facenum[mesh_id])
        mesh_key = f"mesh-{mesh_id}"
        mesh_entry = {
            "id": mesh_id,
            "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_MESH, mesh_id),
            "vertices_mm": model.mesh_vert[
                vert_start : vert_start + vert_count
            ].tolist(),
            "faces_vertex_indices": model.mesh_face[
                face_start : face_start + face_count
            ].tolist(),
            "reference_position_mm": model.mesh_pos[mesh_id].tolist(),
            "reference_quaternion_wxyz": model.mesh_quat[mesh_id].tolist(),
        }
        if hasattr(model, "mesh_scale"):
            mesh_entry["scale"] = model.mesh_scale[mesh_id].tolist()
        meshes[mesh_key] = mesh_entry

    materials = {
        f"material-{material_id}": _material_record(mujoco, model, material_id)
        for material_id in range(model.nmat)
    }
    bodies = []
    for body_id in range(model.nbody):
        parent_id = int(model.body_parentid[body_id])
        bodies.append(
            {
                "id": body_id,
                "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_BODY, body_id),
                "parent_id": parent_id if body_id else None,
                "parent_name": _name(
                    mujoco, model, mujoco.mjtObj.mjOBJ_BODY, parent_id
                )
                if body_id
                else None,
                "local_position_parent_frame_mm": model.body_pos[body_id].tolist(),
                "local_quaternion_parent_frame_wxyz": model.body_quat[
                    body_id
                ].tolist(),
                "world_rest_position_mm": data.xpos[body_id].tolist(),
                "world_rest_quaternion_wxyz": data.xquat[body_id].tolist(),
                "mass_raw_model_units": float(model.body_mass[body_id]),
                "inertia_diagonal_raw_model_units": model.body_inertia[
                    body_id
                ].tolist(),
            }
        )

    geoms = []
    mesh_type_id = int(mujoco.mjtGeom.mjGEOM_MESH)
    for geom_id in range(model.ngeom):
        body_id = int(model.geom_bodyid[geom_id])
        material_id = int(model.geom_matid[geom_id])
        mesh_id = (
            int(model.geom_dataid[geom_id])
            if int(model.geom_type[geom_id]) == mesh_type_id
            else None
        )
        geoms.append(
            {
                "id": geom_id,
                "name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_GEOM, geom_id),
                "body_id": body_id,
                "body_name": _name(mujoco, model, mujoco.mjtObj.mjOBJ_BODY, body_id),
                "type_id": int(model.geom_type[geom_id]),
                "mesh_ref": f"mesh-{mesh_id}" if mesh_id is not None else None,
                "material_ref": f"material-{material_id}"
                if material_id >= 0
                else None,
                "local_position_body_frame_mm": model.geom_pos[geom_id].tolist(),
                "local_quaternion_body_frame_wxyz": model.geom_quat[
                    geom_id
                ].tolist(),
                "world_rest_position_mm": data.geom_xpos[geom_id].tolist(),
                "world_rest_quaternion_wxyz": _quat_from_mat(
                    mujoco, data.geom_xmat[geom_id]
                ),
                "geom_rgba": model.geom_rgba[geom_id].tolist(),
                "contype": int(model.geom_contype[geom_id]),
                "conaffinity": int(model.geom_conaffinity[geom_id]),
                "group": int(model.geom_group[geom_id]),
            }
        )

    joints = [_joint_record(ctx, joint_id) for joint_id in range(model.njnt)]
    export = {
        "schema": "flybrain.blender-transfer.v2",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "coordinate_convention": {
            "length_unit": "millimeter",
            "positions": "raw compiled MuJoCo model coordinates",
            "quaternion_order": "w,x,y,z",
            "axes": "MuJoCo joint axis in its owning body frame; runtime world anchors and axes exported separately",
            "faces": "zero-based triangle vertex indices",
        },
        "provenance_and_license": {
            "integration": "FlyGym 2.1.0 experimental FlyBody integration",
            "flygym_repository": "https://github.com/NeLy-EPFL/flygym",
            "flygym_license": "Apache-2.0 (installed package notice)",
            "flygym_license_url": "https://github.com/NeLy-EPFL/flygym/blob/main/LICENSE",
            "original_flybody_repository": "https://github.com/TuragaLab/flybody",
            "original_flybody_license_observed": "Apache-2.0",
            "original_flybody_license_url": "https://github.com/TuragaLab/flybody/blob/master/LICENSE",
            "publication_doi": "https://doi.org/10.1038/s41586-025-09029-4",
            "asset_revision": FLYBODY_FULLSIZE_MESH_DIR,
            "asset_source_prefix_url": (
                "https://datasets.epfl.ch/nely-public-share/flygym_assets/"
                f"{FLYBODY_FULLSIZE_MESH_DIR}/"
            ),
            "scope_note": "Not a legal conclusion about downstream use.",
        },
        "model_counts": {
            "bodies": int(model.nbody),
            "joints": int(model.njnt),
            "geoms": int(model.ngeom),
            "meshes": int(model.nmesh),
            "mesh_vertices": int(model.mesh_vertnum.sum()),
            "mesh_faces": int(model.mesh_facenum.sum()),
            "materials": int(model.nmat),
        },
        "bodies": bodies,
        "joints": joints,
        "geoms": geoms,
        "materials": materials,
        "meshes": meshes,
    }
    path = attempt / "blender-transfer.json"
    _write_json(path, export, compact=True)
    return {"path": path.name, "bytes": path.stat().st_size, "sha256": _sha256(path)}


def _asset_manifest() -> dict[str, Any]:
    from flygym.compose.fly.flybody import FLYBODY_FULLSIZE_MESH_DIR
    from flygym.utils.assets_lazy_loading import S3_BUCKET, S3_ENDPOINT, S3_ROOT_PREFIX

    asset_dir = FLYGYM_CACHE / FLYBODY_FULLSIZE_MESH_DIR
    if not asset_dir.is_dir():
        raise RuntimeError(f"FlyBody asset cache was not populated: {asset_dir}")
    files = []
    aggregate = hashlib.sha256()
    for path in sorted(asset_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(asset_dir).as_posix()
        file_hash = _sha256(path)
        aggregate.update(rel.encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(bytes.fromhex(file_hash))
        files.append({"path": rel, "bytes": path.stat().st_size, "sha256": file_hash})
    return {
        "asset_revision": FLYBODY_FULLSIZE_MESH_DIR,
        "source_prefix_url": (
            f"{S3_ENDPOINT}/{S3_BUCKET}/{S3_ROOT_PREFIX}/"
            f"{FLYBODY_FULLSIZE_MESH_DIR}/"
        ),
        "cache_path": str(asset_dir.relative_to(ROOT)),
        "file_count": len(files),
        "total_bytes": sum(item["bytes"] for item in files),
        "aggregate_path_and_content_sha256": aggregate.hexdigest(),
        "files": files,
    }


def _source_manifest() -> dict[str, Any]:
    import flygym

    package_root = Path(flygym.__file__).resolve().parent
    dist = importlib.metadata.distribution("flygym")
    license_entry = next(
        (
            item
            for item in (dist.files or [])
            if item.as_posix().endswith(".dist-info/licenses/LICENSE")
        ),
        None,
    )
    paths = {
        "flybody_integration": package_root / "compose" / "fly" / "flybody.py",
        "flybody_anatomy": package_root / "flybody" / "anatomy_flybody.py",
        "source_xml": package_root / "assets" / "model" / "flybody" / "fruitfly.xml",
        "rigging": package_root / "assets" / "model" / "flybody" / "rigging.yaml",
        "joints": package_root / "assets" / "model" / "flybody" / "joints.yaml",
        "actuators": package_root / "assets" / "model" / "flybody" / "actuators.yaml",
        "neutral_pose": package_root
        / "assets"
        / "model"
        / "flybody"
        / "pose"
        / "neutral"
        / "yaw_roll_pitch.yaml",
        "mujoco_globals": package_root
        / "assets"
        / "model"
        / "flybody"
        / "mujoco_globals.yaml",
        "visuals": package_root / "assets" / "model" / "flybody" / "visuals.yaml",
    }
    if license_entry is not None:
        paths["flygym_installed_license"] = Path(dist.locate_file(license_entry))
    return {
        key: {
            "installed_path": str(path),
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for key, path in paths.items()
    }


def run(output_root: Path) -> Path:
    FLYGYM_CACHE.mkdir(parents=True, exist_ok=True)
    MPL_CACHE.mkdir(parents=True, exist_ok=True)
    os.environ["FLYGYM_ASSET_CACHE_DIR"] = str(FLYGYM_CACHE)
    os.environ["MPLCONFIGDIR"] = str(MPL_CACHE)
    attempt = _make_attempt_dir(output_root)
    started = time.perf_counter()
    try:
        ctx = _build_model()
        model, data, mujoco = ctx["model"], ctx["data"], ctx["mujoco"]
        _reset(ctx)
        reset_a = data.qpos.copy()
        _reset(ctx)
        reset_b = data.qpos.copy()

        static_renders = [
            _render(ctx, attempt / "front-rest.png", "front"),
            _render(ctx, attempt / "side-rest.png", "side"),
            _render(ctx, attempt / "top-rest.png", "top"),
        ]
        trials = []
        trial_specs = (
            ("neutral_20ms", 0.0),
            ("pitch_plus_0.15rad_20ms", PITCH_DELTA_RAD),
            ("pitch_minus_0.15rad_20ms", -PITCH_DELTA_RAD),
        )
        for label, delta in trial_specs:
            trial = _run_trial(ctx, label, delta)
            trial["renders"] = [
                _render(ctx, attempt / f"front-{label}.png", "front"),
                _render(ctx, attempt / f"side-{label}.png", "side"),
                _render(ctx, attempt / f"top-{label}.png", "top"),
            ]
            trials.append(trial)

        wing_specs = {
            "joints": [_joint_record(ctx, jid) for jid in ctx["wing_joint_ids"]],
            "actuators": [
                _actuator_record(ctx, aid) for aid in ctx["wing_actuator_ids"]
            ],
            "bodies": _wing_body_records(ctx),
            "geoms": _wing_geom_records(ctx),
        }
        transfer = _export_blender(ctx, attempt)

        neutral_final = trials[0]["final"]["joint_position_rad"]
        plus_final = trials[1]["final"]["joint_position_rad"]
        minus_final = trials[2]["final"]["joint_position_rad"]
        pitch_names = [name for name in neutral_final if "-pitch" in name]
        pitch_effects = {
            name: {
                "plus_vs_neutral_final_rad": plus_final[name] - neutral_final[name],
                "minus_vs_neutral_final_rad": minus_final[name] - neutral_final[name],
                "plus_vs_minus_final_rad": plus_final[name] - minus_final[name],
            }
            for name in pitch_names
        }
        all_scalars = []
        for trial in trials:
            all_scalars.extend(trial["joint_delta_rad"].values())
        validations = {
            "native_timestep_is_0.1ms": math.isclose(
                float(model.opt.timestep), 0.0001, rel_tol=0.0, abs_tol=1e-15
            ),
            "each_trial_is_exactly_20ms": all(
                trial["steps"] == 200
                and math.isclose(
                    trial["final"]["time_s"], TRIAL_DURATION_S, abs_tol=1e-12
                )
                for trial in trials
            ),
            "reset_qpos_is_bit_exact": bool(ctx["np"].array_equal(reset_a, reset_b)),
            "six_wing_hinges": len(ctx["wing_joint_ids"]) == 6,
            "six_position_actuators": len(ctx["wing_actuator_ids"]) == 6,
            "pitch_final_order_matches_targets": all(
                plus_final[name] > neutral_final[name] > minus_final[name]
                for name in pitch_names
            ),
            "finite_joint_deltas": all(math.isfinite(float(v)) for v in all_scalars),
            "renders_nonuniform": all(
                render["pixel_std"] > 1.0
                for render in static_renders
                + [render for trial in trials for render in trial["renders"]]
            ),
        }
        if not all(validations.values()):
            raise RuntimeError(f"Wing rig validation failed: {validations}")

        report = {
            "schema": "flybrain.wing-rig-probe.v2",
            "status": "complete",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "attempt_id": attempt.name,
            "runtime": {
                "python": sys.version,
                "platform": platform.platform(),
                "flygym": importlib.metadata.version("flygym"),
                "mujoco": importlib.metadata.version("mujoco"),
                "numpy": importlib.metadata.version("numpy"),
            },
            "construction": {
                "fly_class": "flygym.compose.FlyBody",
                "support_status": "experimental in FlyGym",
                "world": "flygym.compose.TetheredWorld",
                "joint_preset": "FlyBodyJointPreset.ALL_BIOLOGICAL",
                "axis_order": "FlyBodyAxisOrder.YAW_ROLL_PITCH",
                "neutral_pose": "KinematicPosePreset.FLYBODY_NEUTRAL",
                "visuals": "FlyBody.colorize() with the bundled visuals.yaml",
                "actuated_dofs": "the six wing hinges only",
                "actuator_type": "position",
                "actuator_force_limit_override": None,
                "actuator_force_limit_note": "FlyBody position-actuator defaults retained (unlimited force); target angles remain within configured control ranges.",
                "spawn_position_mm": list(SPAWN_POSITION_MM),
                "root_constraint": "tethered/mocap",
            },
            "model": {
                "counts": {
                    "bodies": int(model.nbody),
                    "joints": int(model.njnt),
                    "degrees_of_freedom": int(model.nv),
                    "actuators": int(model.nu),
                    "geoms": int(model.ngeom),
                    "meshes": int(model.nmesh),
                    "mesh_vertices": int(model.mesh_vertnum.sum()),
                    "mesh_faces": int(model.mesh_facenum.sum()),
                },
                "native_timestep_s": float(model.opt.timestep),
                "gravity_mm_s2": model.opt.gravity.tolist(),
                "medium_density_raw_model_units": float(model.opt.density),
                "medium_viscosity_raw_model_units": float(model.opt.viscosity),
                "wind_raw_model_units": model.opt.wind.tolist(),
                "integrator_id": int(model.opt.integrator),
                "fluid_force_array_available": hasattr(data, "qfrc_fluid"),
                "wing": wing_specs,
            },
            "trials": trials,
            "pitch_effects_at_20ms": pitch_effects,
            "static_renders": static_renders,
            "blender_transfer": transfer,
            "assets": _asset_manifest(),
            "installed_sources": _source_manifest(),
            "provenance_and_license": {
                "flygym_homepage": "https://neuromechfly.org/",
                "flygym_repository": "https://github.com/NeLy-EPFL/flygym",
                "flygym_license_expression_from_installed_metadata": "Apache-2.0",
                "flygym_license_url": "https://github.com/NeLy-EPFL/flygym/blob/main/LICENSE",
                "original_flybody_repository": "https://github.com/TuragaLab/flybody",
                "original_flybody_license_observed": "Apache-2.0",
                "original_flybody_license_url": "https://github.com/TuragaLab/flybody/blob/master/LICENSE",
                "publication_doi": "https://doi.org/10.1038/s41586-025-09029-4",
                "asset_origin": "FlyGym public EPFL datasets bucket, versioned prefix recorded in assets.asset_revision",
                "scope_note": "These are upstream notices and provenance, not a legal conclusion about any downstream use.",
            },
            "validations": validations,
            "interpretation_limits": [
                "This is a tethered articulation probe, not a flight demonstration.",
                "Targets are prescribed position controls, not muscle or neural commands.",
                "No explicit blade-element, lift, wake, or flapping-wing aerodynamic model was added by this probe.",
                "The compiled model has nonzero MuJoCo density and viscosity; any generic MuJoCo fluid force is reported separately and is not validated as fly aerodynamics.",
                "Force, mass, and inertia numbers are retained in the model's raw millimeter-based unit convention unless explicitly labeled otherwise.",
            ],
            "elapsed_wall_s": time.perf_counter() - started,
        }
        _write_json(attempt / "probe.json", report)
        print(str(attempt.resolve()))
        return attempt
    except Exception as exc:
        failure = {
            "schema": "flybrain.wing-rig-probe.v1",
            "status": "failed",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "attempt_id": attempt.name,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "elapsed_wall_s": time.perf_counter() - started,
        }
        _write_json(attempt / "failure.json", failure)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="Parent directory for a unique attempt folder.",
    )
    args = parser.parse_args()
    run(args.output_root.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
