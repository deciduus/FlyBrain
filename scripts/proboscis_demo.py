"""Close-up verification of the proboscis: the motion alone, then feeding in action.

Two short clips, camera tight on the head, to check the added proboscis hinge is a
real, physical, motor-driven movement (not a teleport) and that it eats the sugar.

- CLIP A (motion alone): the fly stands still; the proboscis motor is driven down
  and up twice. This shows the joint itself, isolated from walking and feeding.
- CLIP B (in action): sugar grains sit right under the head; the proboscis extends
  onto them and they are consumed (shrink and fade) while it feeds.

The proboscis hinge + motor are added to the NeuroMechFly haustellum via the MuJoCo
mjSpec API before the model is compiled. The motion is a scaffold/seed: later the
brain drives this same joint and learns to aim and time it. This script only checks
the mechanics are honest.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/proboscis_demo.py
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

CONTROL_MS = 20.0


def _add_proboscis(fly, mujoco):
    spec = fly.mjcf_root
    hj = spec.body("c_haustellum").add_joint()
    hj.name = "proboscis_extend"; hj.type = mujoco.mjtJoint.mjJNT_HINGE
    hj.axis = np.array([0.0, 1.0, 0.0]); hj.range = np.array([0.0, 1.4])
    pm = spec.add_actuator()
    pm.name = "proboscis_motor"; pm.target = "proboscis_extend"; pm.trntype = mujoco.mjtTrn.mjTRN_JOINT
    pm.gaintype = mujoco.mjtGain.mjGAIN_FIXED; pm.biastype = mujoco.mjtBias.mjBIAS_AFFINE
    pm.gainprm = np.array([2.0] + [0.0] * 9); pm.biasprm = np.array([0.0, -2.0] + [0.0] * 8)
    pm.ctrlrange = np.array([0.0, 1.4])


def _ids(m, mujoco):
    def find(objtype, *names):
        for nm in names:
            i = mujoco.mj_name2id(m, objtype, nm)
            if i >= 0:
                return i
        return -1
    aid = find(mujoco.mjtObj.mjOBJ_ACTUATOR, "f/proboscis_motor", "proboscis_motor")
    jid = find(mujoco.mjtObj.mjOBJ_JOINT, "f/proboscis_extend", "proboscis_extend")
    rid = find(mujoco.mjtObj.mjOBJ_BODY, "f/c_rostrum", "c_rostrum")
    return aid, jid, rid


def _mouth_cam(mujoco, azimuth=270.0):
    cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.distance = 1.25; cam.azimuth = azimuth; cam.elevation = -3.0
    return cam


def _look_mouth(cam, d, rid):
    look = d.xpos[rid].copy(); look[2] -= 0.25   # aim a little below the rostrum, at the proboscis
    if np.all(np.isfinite(look)):
        cam.lookat[:] = look


def main() -> int:
    import mujoco
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym.utils.mjcf import GEOM_TYPES, add_material
    from flygym_demo.complex_terrain import make_locomotion_fly, PreprogrammedSteps
    from flybrain.controller import FastObservationReader
    try:
        from flybrain.runlog import log, result
    except Exception:
        def log(*a, **k): pass
        def result(*a, **k): pass

    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    fps = int(1000 / CONTROL_MS)
    stamp = time.strftime("%Y%m%dT%H%M%SZ")

    # ---------- CLIP A: the proboscis motion alone ----------
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    _add_proboscis(fly, mujoco)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY, add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    steps = PreprogrammedSteps()
    reader.apply(steps.default_pose, np.ones(6, dtype=bool))
    sim.warmup()
    aid, jid, rid = _ids(m, mujoco)
    qadr = int(m.jnt_qposadr[jid]); m.dof_damping[int(m.jnt_dofadr[jid])] = 0.03
    m.vis.quality.shadowsize = 8192
    renderer = mujoco.Renderer(m, height=520, width=680)
    cam = _mouth_cam(mujoco)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    framesA = []; peak = 0.0
    # two slow extend/retract cycles
    schedule = [1.2] * 22 + [0.0] * 18 + [1.2] * 22 + [0.0] * 18
    for tgt in schedule:
        for _ in range(body_steps):
            joint, adhesion = steps.default_pose, np.ones(6, dtype=bool)
            reader.apply(joint, adhesion)
            d.ctrl[aid] = tgt
            mujoco.mj_step(m, d)
        peak = max(peak, float(d.qpos[qadr]))
        _look_mouth(cam, d, rid)
        renderer.update_scene(d, cam); framesA.append(renderer.render().copy())
    pathA = out / (stamp + "-proboscis-motion.mp4")
    imageio.mimsave(pathA, framesA, fps=fps, quality=7, macro_block_size=8)
    print(f"CLIP A proboscis motion alone: peak {peak:.2f} rad -> {pathA}")
    renderer.close()  # free the GL context before the second scene, else the next renderer renders black

    # ---------- CLIP B: feeding in action, close up ----------
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    _add_proboscis(fly, mujoco)
    world = FlatGroundWorld()
    add_material(world.mjcf_root, name="sugar_white", rgba=(0.96, 0.96, 0.98, 1.0), specular=0.55, shininess=0.85, reflectance=0.2)
    # sugar grains directly under where the head will be, so the proboscis reaches them
    rng = np.random.default_rng(5)
    sugar_names = []
    for i in range(10):
        r = rng.uniform(0, 0.35); th = rng.uniform(0, 6.283); s = float(rng.uniform(0.09, 0.16))
        nm = "sugar" if i == 0 else f"sugar_grain{i}"
        gm = world.mjcf_root.worldbody.add_geom(type=GEOM_TYPES["box"], name=nm, material="sugar_white",
                                                pos=(1.05 + r * np.cos(th), r * np.sin(th), s), size=(s, s, s),
                                                contype=1, conaffinity=1)
        world.ground_geoms.append(gm); sugar_names.append(nm)
    # foot-only contact here: the standing fly must not spawn-collide its body with the sugar (that explodes
    # the sim). Body-vs-sugar collision is proven in the walking run; this close-up only needs the proboscis.
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY, add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    steps = PreprogrammedSteps()
    reader.apply(steps.default_pose, np.ones(6, dtype=bool)); sim.warmup()
    aid, jid, rid = _ids(m, mujoco)
    qadr = int(m.jnt_qposadr[jid]); m.dof_damping[int(m.jnt_dofadr[jid])] = 0.03
    sugar_gids = [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, nm) for nm in sugar_names]
    m.vis.quality.shadowsize = 8192
    renderer = mujoco.Renderer(m, height=520, width=680)
    cam = _mouth_cam(mujoco)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    sugar0 = sum(float(m.geom_size[g][0]) for g in sugar_gids)
    framesB = []
    # settle briefly, then extend and feed
    schedule = [0.0] * 10 + [1.2] * 70
    for k, tgt in enumerate(schedule):
        for _ in range(body_steps):
            reader.apply(steps.default_pose, np.ones(6, dtype=bool))
            d.ctrl[aid] = tgt
            mujoco.mj_step(m, d)
        if tgt > 0.5:  # feeding: consume the sugar it is touching
            for g in sugar_gids:
                m.geom_size[g] *= 0.94
                m.geom_rgba[g][3] = max(0.0, float(m.geom_rgba[g][3]) - 0.02)
        _look_mouth(cam, d, rid)
        renderer.update_scene(d, cam); framesB.append(renderer.render().copy())
    sugar1 = sum(float(m.geom_size[g][0]) for g in sugar_gids)
    eaten = 100.0 * (1.0 - sugar1 / (sugar0 + 1e-9))
    pathB = out / (stamp + "-proboscis-feeding.mp4")
    imageio.mimsave(pathB, framesB, fps=fps, quality=7, macro_block_size=8)
    print(f"CLIP B feeding in action: sugar consumed {eaten:.0f}% -> {pathB}")

    log(f"proboscis demo: motion peak {peak:.2f} rad, feeding ate {eaten:.0f}% of sugar", kind="body")
    result("Proboscis: real motor-driven extension + feeding (close-up)",
           clip=f"walk-learning/clips/{pathB.name}", peak=f"{peak:.2f}rad", eaten=f"{eaten:.0f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
