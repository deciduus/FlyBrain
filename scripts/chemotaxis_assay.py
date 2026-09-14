"""Chemotaxis assay: the brain smells a sugar source and steers the body to it.

A real fly experiment. The innate stepping is provided by the validated walking
controller (a stand-in for the genetic ventral-nerve-cord gait a fly is born with).
The connectome brain does the part that matters and that we have working: a sugar
source emits odor; the left and right antennal receptors are driven by the
concentration at each side; the brain's antennal-lobe projection neurons represent
which side smells stronger; that left-right difference steers the walk. The brain
senses and chooses; the innate gait carries it.

Run in the FlyGym venv (needs pyarrow, mujoco, flygym):
    .runtime/flygym/Scripts/python.exe scripts/chemotaxis_assay.py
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

SECONDS = 8.0
CONTROL_MS = 20.0            # brain observation + body update window
BRAIN_BIN_MS = 5.0
SOURCE_DIST = 28.0          # mm
ANTENNA_HALF = 0.25         # mm, half antennal separation (bilateral gradient)
ODOR_SCALE = 10.0           # mm, falloff (steep near the fly so the L/R difference is usable)
ODOR_DRIVE = 12.0           # peak ORN current at the source
BASE_AMP = 1.0              # forward CPG amplitude
TURN_GAIN = 0.9            # left-right PN difference -> turn


def _heading(quat):
    w, x, y, z = quat
    fx = 1 - 2 * (y * y + z * z); fy = 2 * (x * y + w * z)
    n = (fx * fx + fy * fy) ** 0.5 + 1e-9
    fx, fy = fx / n, fy / n
    return (fx, fy), (-fy, fx)


def main() -> int:
    import mujoco
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import make_locomotion_fly, PreprogrammedSteps
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flybrain.brain_probe import import_native_brain
    from flybrain.brain_configuration import configure_brain, load_configuration
    from flybrain.odor_world import ReceptorIndex
    from scripts.probe_olfactory_route import background_currents, load_annotations
    try:
        from flybrain.runlog import log
    except Exception:
        def log(*a, **k): pass

    src = ROOT / ".runtime/brain/source"; graph = src / "outputs/doom/malecns_v1/graph.npz"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    cfg = load_configuration(ROOT / "benchmarks/olfactory-route-rest-final.json")
    brain = NB(graph); damping, _ = configure_brain(cfg, brain, graph)
    ids = np.asarray(brain.ids); types, sides, classes = load_annotations(ROOT, ids)
    bg, _ = background_currents(cfg, int(brain.n), types, classes, ReceptorIndex.from_annotations(ROOT))
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    ornL, ornR, pnL, pnR = mm["ornL"], mm["ornR"], mm["pnL"], mm["pnR"]

    fly = make_locomotion_fly(name="f", add_adhesion=True)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
                  add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    ctrl = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=PreprogrammedSteps())
    ctrl.step(np.array([BASE_AMP, BASE_AMP]), *reader.read()); ctrl.reset(seed=0)

    renderer = mujoco.Renderer(m, height=300, width=460)
    cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 13.0; cam.azimuth = 90.0; cam.elevation = -40.0

    ang = 0.5
    sx, sy = SOURCE_DIST * np.cos(ang), SOURCE_DIST * np.sin(ang)   # sugar ahead and to one side
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    bins = int(CONTROL_MS / BRAIN_BIN_MS)
    windows = int(SECONDS * 1000 / CONTROL_MS)
    frames = []; dist_trace = []
    print(f"chemotaxis assay: sugar at ({sx:.1f},{sy:.1f}) mm, {windows} control windows")
    for wnd in range(windows):
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        hx, hy = float(d.qpos[0]) + fx * 0.3, float(d.qpos[1]) + fy * 0.3
        drive = np.ascontiguousarray(bg.copy(), dtype=np.float32)
        for anten, pool in ((+ANTENNA_HALF, ornL), (-ANTENNA_HALF, ornR)):
            ax, ay = hx + lx * anten, hy + ly * anten
            dd = ((ax - sx) ** 2 + (ay - sy) ** 2) ** 0.5
            drive[pool] += np.float32(ODOR_DRIVE * np.exp(-(dd * dd) / (2 * ODOR_SCALE * ODOR_SCALE)))
        pl = pr = 0
        for _ in range(bins):
            counts, _ = damping.step_with_current(drive, BRAIN_BIN_MS)
            pl += int(counts[pnL].sum()); pr += int(counts[pnR].sum())
        turn = TURN_GAIN * (pl - pr) / (pl + pr + 1e-6)            # brain's left-right odor signal -> turn
        signal = np.array([np.clip(BASE_AMP - turn, 0.0, 1.4), np.clip(BASE_AMP + turn, 0.0, 1.4)])
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            reader.apply(joint, adhesion); mujoco.mj_step(m, d)
        dist = float(((d.qpos[0] - sx) ** 2 + (d.qpos[1] - sy) ** 2) ** 0.5)
        dist_trace.append(round(dist, 1))
        cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    start_dist = SOURCE_DIST; reached = start_dist - dist_trace[-1]
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    path = out / (time.strftime("%Y%m%dT%H%M%SZ") + "-chemotaxis.mp4")
    imageio.mimsave(path, frames, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    log(f"chemotaxis assay: closed {reached:+.1f} mm toward sugar ({start_dist:.0f}->{dist_trace[-1]:.0f})", kind="body")
    try:
        from flybrain.runlog import result
        result("Chemotaxis: brain steers to sugar", clip=f"walk-learning/clips/{path.name}",
               closest=f"{min(dist_trace):.0f}mm", start=f"{start_dist:.0f}mm")
    except Exception:
        pass
    print(f"distance to sugar: {dist_trace[0]} -> {dist_trace[-1]} mm (closed {reached:+.1f})")
    print(f"trace: {dist_trace}")
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
