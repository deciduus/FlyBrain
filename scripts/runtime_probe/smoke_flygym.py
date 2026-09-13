"""Exercise the FlyGym 2.1 CPU simulation and save one real MuJoCo frame.

The locomotion setup follows FlyGym's official v2.1 turning-controller tutorial:
https://neuromechfly.org/tutorials/4d_turning_controller/
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "probe"
CACHE_DIR = PROJECT_ROOT / ".runtime" / ".cache"
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(CACHE_DIR / "flygym_assets"))
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_DIR / "matplotlib"))

import numpy as np
from PIL import Image

import flygym
import mujoco
from flygym import Simulation
from flygym.anatomy import BodySegment, ContactBodiesPreset
from flygym.compose import FlatGroundWorld
from flygym.utils.math import Rotation3D
from flygym_demo.complex_terrain import (
    HybridControllerObservation,
    HybridTurningController,
    LocomotionAction,
    PreprogrammedSteps,
    apply_locomotion_action,
    make_locomotion_fly,
)


SEED = 0
SIGNALS = {
    "idle": np.array([0.0, 0.0]),
    "forward": np.array([1.0, 1.0]),
    "left": np.array([0.4, 1.2]),
    "right": np.array([1.2, 0.4]),
}


def make_simulation(*, render: bool) -> tuple:
    fly = make_locomotion_fly(name="probe", add_adhesion=True, colorize=True)
    body_cam = fly.add_tracking_camera(
        name="body_cam",
        pos_offset=(-0.5, -7.5, 0.0),
        rotation=Rotation3D("euler", (1.57, 0.0, 0.0)),
        fovy=35.0,
    )
    world = FlatGroundWorld()
    world.add_fly(
        fly,
        [0, 0, 0.8],
        Rotation3D("quat", [1, 0, 0, 0]),
        bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
        add_ground_contact_sensors=False,
    )
    sim = Simulation(world)
    renderer = None
    if render:
        renderer = sim.set_renderer(
            [body_cam],
            camera_res=(480, 640),
            playback_speed=1.0,
            output_fps=20,
        )
    preprogrammed = PreprogrammedSteps()
    controller = HybridTurningController(
        timestep=sim.timestep,
        preprogrammed_steps=preprogrammed,
    )
    thorax_idx = fly.get_bodysegs_order().index(BodySegment("c_thorax"))
    return fly, body_cam, sim, renderer, preprogrammed, controller, thorax_idx


def reset_trial(fly, sim, preprogrammed, controller) -> np.ndarray:
    sim.reset()
    controller.reset(seed=SEED)
    initial_action = LocomotionAction(
        joint_angles=preprogrammed.default_pose,
        adhesion_onoff=np.ones(6, dtype=bool),
    )
    apply_locomotion_action(sim, fly.name, initial_action)
    sim.warmup()
    return sim.get_body_positions(fly.name).copy()


def run_trial(control: str, duration_s: float, *, render: bool) -> dict:
    fly, camera, sim, renderer, preprogrammed, controller, thorax_idx = make_simulation(
        render=render
    )
    reset_trial(fly, sim, preprogrammed, controller)
    start_position = sim.get_body_positions(fly.name)[thorax_idx].copy()
    start_wall = time.perf_counter()
    n_steps = int(duration_s / sim.timestep)
    rendered_frames = 0
    for _ in range(n_steps):
        obs = HybridControllerObservation.from_sim(sim, fly.name)
        action = controller.step(SIGNALS[control], obs)
        apply_locomotion_action(sim, fly.name, action)
        sim.step()
        if renderer is not None and sim.render_as_needed():
            rendered_frames += 1
    wall_s = time.perf_counter() - start_wall
    end_position = sim.get_body_positions(fly.name)[thorax_idx].copy()
    displacement = end_position - start_position

    if renderer is not None:
        frames = renderer.frames[camera.name]
        if not frames:
            raise RuntimeError("MuJoCo renderer produced no frames")
        Image.fromarray(frames[-1]).save(OUTPUT_DIR / "flygym_smoke.png")
        renderer.close()

    return {
        "control": control,
        "seed": SEED,
        "duration_s": duration_s,
        "steps": n_steps,
        "wall_s": wall_s,
        "step_throughput_hz": n_steps / wall_s,
        "sim_realtime_factor": duration_s / wall_s,
        "rendered_frames": rendered_frames,
        "start_position_mm": start_position.tolist(),
        "end_position_mm": end_position.tolist(),
        "displacement_mm": displacement.tolist(),
        "planar_distance_mm": float(np.linalg.norm(displacement[:2])),
    }


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    results = [
        run_trial("forward", 0.5, render=True),
        run_trial("left", 0.5, render=False),
        run_trial("right", 0.5, render=False),
        run_trial("idle", 0.2, render=False),
        run_trial("forward", 0.5, render=False),
        run_trial("forward", 0.5, render=False),
    ]
    report = {
        "python": os.sys.version.split()[0],
        "flygym": "2.1.0",
        "mujoco": mujoco.__version__,
        "flygym_module": str(Path(flygym.__file__).resolve()),
        "backend": "FlyGym Simulation (MuJoCo CPU stepping)",
        "renderer": "MuJoCo offscreen OpenGL; graphics device selection not inferred",
        "trials": results,
        "repeat_forward_delta_mm": (
            np.asarray(results[-1]["end_position_mm"])
            - np.asarray(results[-2]["end_position_mm"])
        ).tolist(),
    }
    (OUTPUT_DIR / "flygym_smoke.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
