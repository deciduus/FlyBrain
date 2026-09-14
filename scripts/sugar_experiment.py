"""The sugar experiment, multimodal: smell finds it, taste confirms and stops it.

The classic fly assay. A sugar source sits in the arena. Far away, the brain's
antennal receptors smell it bilaterally and its projection neurons steer the walk
toward it (chemotaxis). On contact, the brain's 23 gustatory sugar neurons are
activated (taste), and that taste signal gates the walk down to a stop -- the fly
has found and is feeding on the sugar. Two senses converge: smell to find, taste
to consume. Sight and touch are the next channels to add.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/sugar_experiment.py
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

SECONDS = 10.0
CONTROL_MS = 20.0
BRAIN_BIN_MS = 5.0
SOURCE_DIST = 26.0
ANTENNA_HALF = 0.25
ODOR_SCALE = 10.0
ODOR_DRIVE = 12.0
BASE_AMP = 1.0
TURN_GAIN = 0.9
CONTACT_MM = 9.0           # sugar-drop extent plus the fly's antennal/tarsal reach: taste fires within this
APPROACH_MM = 16.0         # within this the fly slows and straightens to land on the source instead of orbiting it
TASTE_CURRENT = 25.0       # current into the gustatory sugar neurons on contact
SATIATION_TAU = 0.25       # s, how fast the walk stops once tasting


def _heading(quat):
    w, x, y, z = quat
    fx = 1 - 2 * (y * y + z * z); fy = 2 * (x * y + w * z)
    n = (fx * fx + fy * fy) ** 0.5 + 1e-9
    return (fx / n, fy / n), (-fy / n, fx / n)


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
        from flybrain.runlog import log, result
    except Exception:
        def log(*a, **k): pass
        def result(*a, **k): pass

    src = ROOT / ".runtime/brain/source"; graph = src / "outputs/doom/malecns_v1/graph.npz"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    cfg = load_configuration(ROOT / "benchmarks/olfactory-route-rest-final.json")
    brain = NB(graph); damping, _ = configure_brain(cfg, brain, graph)
    ids = np.asarray(brain.ids); types, sides, classes = load_annotations(ROOT, ids)
    bg, _ = background_currents(cfg, int(brain.n), types, classes, ReceptorIndex.from_annotations(ROOT))
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    ornL, ornR, pnL, pnR, sugar = mm["ornL"], mm["ornR"], mm["pnL"], mm["pnR"], mm["sugar"]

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

    ang = 0.5; sx, sy = SOURCE_DIST * np.cos(ang), SOURCE_DIST * np.sin(ang)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    bins = int(CONTROL_MS / BRAIN_BIN_MS)
    windows = int(SECONDS * 1000 / CONTROL_MS)
    alpha_sat = np.exp(-CONTROL_MS / 1000 / SATIATION_TAU)
    frames = []; dist_trace = []; drive_state = BASE_AMP; tasted_at = None
    print(f"sugar experiment: source at ({sx:.1f},{sy:.1f}) mm")
    for wnd in range(windows):
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        hx, hy = float(d.qpos[0]) + fx * 0.3, float(d.qpos[1]) + fy * 0.3
        dist = float(((d.qpos[0] - sx) ** 2 + (d.qpos[1] - sy) ** 2) ** 0.5)
        drive = np.ascontiguousarray(bg.copy(), dtype=np.float32)
        for anten, pool in ((+ANTENNA_HALF, ornL), (-ANTENNA_HALF, ornR)):
            ax, ay = hx + lx * anten, hy + ly * anten
            dd = ((ax - sx) ** 2 + (ay - sy) ** 2) ** 0.5
            drive[pool] += np.float32(ODOR_DRIVE * np.exp(-(dd * dd) / (2 * ODOR_SCALE * ODOR_SCALE)))
        tasting = dist < CONTACT_MM
        if tasting:
            drive[sugar] += np.float32(TASTE_CURRENT)      # taste: gustatory sugar neurons on contact
        pl = pr = sug = 0
        for _ in range(bins):
            counts, _ = damping.step_with_current(drive, BRAIN_BIN_MS)
            pl += int(counts[pnL].sum()); pr += int(counts[pnR].sum()); sug += int(counts[sugar].sum())
        # slow to land on the source instead of orbiting it (proximity brake)
        approach = float(np.clip(dist / APPROACH_MM, 0.25, 1.0))
        # near the source the two antennae smell the same, so the turn jitters -- commit forward (straighten)
        turn = TURN_GAIN * (pl - pr) / (pl + pr + 1e-6) * approach
        # satiation latches: once the sugar neurons taste sugar, the fly stays and feeds (walk stops for good)
        if tasting and sug > 0 and tasted_at is None:
            tasted_at = round(wnd * CONTROL_MS / 1000, 2)
        target = 0.0 if tasted_at is not None else BASE_AMP * approach
        drive_state = alpha_sat * drive_state + (1 - alpha_sat) * target
        signal = np.array([np.clip(drive_state - turn, 0.0, 1.4), np.clip(drive_state + turn, 0.0, 1.4)])
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            reader.apply(joint, adhesion); mujoco.mj_step(m, d)
        dist_trace.append(round(float(((d.qpos[0] - sx) ** 2 + (d.qpos[1] - sy) ** 2) ** 0.5), 1))
        cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    path = out / (time.strftime("%Y%m%dT%H%M%SZ") + "-sugar.mp4")
    imageio.mimsave(path, frames, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    closest = min(dist_trace); final = dist_trace[-1]
    fed = tasted_at is not None and final < CONTACT_MM + 2
    log(f"sugar experiment: closest {closest:.0f} mm, tasted at {tasted_at}s, fed={fed}", kind="body")
    result("Sugar experiment: smell finds, taste stops", clip=f"walk-learning/clips/{path.name}",
           closest=f"{closest:.0f}mm", tasted=f"{tasted_at}s" if tasted_at else "no", fed="yes" if fed else "no")
    print(f"closest to sugar: {closest} mm | tasted at {tasted_at} s | fed (found+tasted+stopped): {fed}")
    print(f"distance trace: {dist_trace}")
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
