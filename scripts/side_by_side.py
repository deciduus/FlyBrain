"""Side-by-side: the built-in proper walker vs the brain-driven fly.

Left: FlyGym's hybrid turning controller walking straight ([1.0, 1.0] amplitudes) --
proof that this body physics can walk. Right: the same body driven only by the
connectome brain's leg motor neurons (base weights, walk drive). Nothing is imposed
on the brain; this is observation, so we can see the gap between a working gait and
the brain's honest attempt. Renders both into one clip.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/side_by_side.py
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(ROOT / ".runtime/.cache/flygym_assets"))
os.environ.setdefault("NUMBA_CACHE_DIR", str(ROOT / ".runtime/.cache/numba"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".runtime/.cache/matplotlib"))

SECONDS = 4.0
RENDER_EVERY_S = 0.02


def make_sim(mujoco):
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import make_locomotion_fly
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
                  add_ground_contact_sensors=False)
    return fly, Simulation(world)


def renderer_for(mujoco, m):
    r = mujoco.Renderer(m, height=300, width=360)
    cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 9.0; cam.azimuth = 90.0; cam.elevation = -18.0
    return r, cam


def run_reference(mujoco, frames_at):
    """FlyGym hybrid turning controller walking straight; capture frames at the given step indices."""
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flygym_demo.complex_terrain import PreprogrammedSteps
    fly, sim = make_sim(mujoco); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    ctrl = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=PreprogrammedSteps())
    ctrl.step(np.array([1.0, 1.0]), *reader.read()); ctrl.reset(seed=0)
    r, cam = renderer_for(mujoco, m)
    frames = {}
    total = int(SECONDS / sim.timestep)
    amp = np.array([1.0, 1.0])
    for i in range(total):
        joint, adhesion = ctrl.step(amp, *reader.read())
        reader.apply(joint, adhesion)
        mujoco.mj_step(m, d)
        if i in frames_at:
            cam.lookat[:] = d.qpos[:3]; r.update_scene(d, cam); frames[i] = r.render().copy()
    return frames


def run_brain(mujoco, frames_at):
    """The body driven by the connectome brain's leg motor neurons (base weights)."""
    from flybrain.brain_probe import import_native_brain
    from flybrain.damped import Damping
    src = ROOT / ".runtime/brain/source"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    brain = NB(src / "outputs/doom/malecns_v1/graph.npz"); damping = Damping(brain)
    fly, sim = make_sim(mujoco); m, d = sim.mj_model, sim.mj_data
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    cell_index = mm["cell_index"]; actuator = mm["actuator"].astype(str); sign = mm["sign"]; motor = mm["motor"]
    neutral = np.asarray(fly._get_neutral_ctrl(m), dtype=np.float64).copy()
    per_actuator = {}
    for cell, act, sg in zip(cell_index, actuator, sign):
        idx = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"f/{act}-position")
        if idx >= 0:
            per_actuator.setdefault(idx, []).append((int(cell), int(sg)))
    walk = np.zeros(int(brain.n), dtype=np.float32); walk[motor] = 12.0
    r, cam = renderer_for(mujoco, m)
    frames = {}
    bins = int(SECONDS * 1000 / 5.0)
    step_i = 0
    for b in range(bins):
        counts, _ = damping.step_with_current(walk, 5.0)
        for idx, group in per_actuator.items():
            net = sum(sg * int(counts[c]) for c, sg in group) / 5.0
            d.ctrl[idx] = neutral[idx] + 0.8 * net
        for _ in range(50):
            if step_i in frames_at:
                cam.lookat[:] = d.qpos[:3]; r.update_scene(d, cam); frames[step_i] = r.render().copy()
            mujoco.mj_step(m, d); step_i += 1
    return frames


def label(mujoco, img, text, color):
    # simple text banner via PIL
    from PIL import Image, ImageDraw
    im = Image.fromarray(img); dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, im.width, 22], fill=(13, 18, 25))
    dr.text((8, 5), text, fill=color)
    return np.asarray(im)


def main() -> int:
    import mujoco
    dt = 0.0001
    frames_at = set(int(round(k * RENDER_EVERY_S / dt)) for k in range(int(SECONDS / RENDER_EVERY_S)))
    print("rendering reference walker..."); ref = run_reference(mujoco, frames_at)
    print("rendering brain-driven fly..."); brainf = run_brain(mujoco, frames_at)
    order = sorted(frames_at)
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    stitched = []
    for i in order:
        if i in ref and i in brainf:
            a = label(mujoco, ref[i], "proper walker (FlyGym)", (84, 214, 138))
            b = label(mujoco, brainf[i], "brain-driven (connectome)", (240, 112, 158))
            stitched.append(np.concatenate([a, b], axis=1))
    import imageio.v2 as imageio
    path = out / (time.strftime("%Y%m%dT%H%M%SZ") + "-sidebyside.mp4")
    imageio.mimsave(path, stitched, fps=30, quality=6, macro_block_size=8)
    try:
        from flybrain.runlog import log
        log("side-by-side: proper walker vs brain-driven fly rendered", kind="body", clip=str(path.name))
        from flybrain.runlog import result
        result("Side by side: proper walker vs brain-driven", clip=f"walk-learning/clips/{path.name}")
    except Exception:
        pass
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
