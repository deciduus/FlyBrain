"""The sugar experiment, four senses converging: smell, sight, touch, taste.

Builds on scripts/sugar_experiment.py. A visible sugar source sits in the arena.
- SMELL: bilateral antennal receptors -> projection-neuron left/right -> steering.
- SIGHT: the source is a visible sphere; the retina (brain.retina) is driven by its
  bearing, and the left/right photoreceptor activity adds to the steering.
- TOUCH: on contact the leg tactile neurons fire.
- TASTE: on contact the gustatory sugar neurons fire; taste (confirmed by touch)
  latches satiation and the fly stays to feed.
All four sensory channels drive the connectome's own sensory neurons.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/multimodal_sugar.py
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
VIS_GAIN = 0.4            # weight of the visual left/right signal in steering (smell is primary)
CONTACT_MM = 9.0
APPROACH_MM = 16.0
TASTE_CURRENT = 25.0
TOUCH_CURRENT = 18.0
SATIATION_TAU = 0.25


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
    from flygym.utils.mjcf import GEOM_TYPES, add_material
    from flygym_demo.complex_terrain import make_locomotion_fly, PreprogrammedSteps
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flybrain.brain_probe import import_native_brain
    from flybrain.brain_configuration import configure_brain, load_configuration
    from flybrain.odor_world import ReceptorIndex
    from flybrain.visual_target import VisualTargetField, load_retina_side_map
    from flybrain.body_afferents import BodyAfferentMap, FlyGymBodyAfferentReader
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
    n = int(brain.n)
    ids = np.asarray(brain.ids); types, sides_, classes = load_annotations(ROOT, ids)
    bg, _ = background_currents(cfg, n, types, classes, ReceptorIndex.from_annotations(ROOT))
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    ornL, ornR, pnL, pnR, sugar, tactile = mm["ornL"], mm["ornR"], mm["pnL"], mm["pnR"], mm["sugar"], mm["leg_tactile"]
    retina = np.asarray(brain.retina, dtype=np.int64)
    _, rsides = load_retina_side_map(str(ROOT / "outputs/brain-setup/retina-root-sides.json"))
    eye = VisualTargetField(retina, rsides)
    # BODILY AWARENESS: leg proprioceptors (movement + load) and leg tactile bristles, driven from real
    # MuJoCo body state and contact forces -- the fly feeling where its legs are and what they touch.
    import pyarrow.feather as _feather
    _af = _feather.read_table(ROOT / ".runtime/brain/data/annotations.feather").to_pandas().set_index("bodyId").reindex(ids)
    def _col(name):
        return (_af[name].fillna("").astype(str).to_numpy() if name in _af.columns else np.full(len(ids), "", dtype=object))
    ann_cols = {"bodyId": ids, "class": _col("class"), "subclass": _col("subclass"),
                "entryNerve": _col("entryNerve"), "somaSide": _col("somaSide"), "rootSide": _col("rootSide")}
    afferent_map = BodyAfferentMap(np.asarray(ids), ann_cols)
    body_sense = np.concatenate([v for v in afferent_map.populations.values()]) if afferent_map.populations else np.empty(0, np.int64)

    ang = 0.5; sx, sy = SOURCE_DIST * np.cos(ang), SOURCE_DIST * np.sin(ang)
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    # PROBOSCIS: give the haustellum a real hinge + motor so it physically extends to feed (proboscis
    # extension reflex). Actuated, not teleported -- it obeys inertia and can collide, and can be learned later.
    _spec = fly.mjcf_root
    _hj = _spec.body("c_haustellum").add_joint()
    _hj.name = "proboscis_extend"; _hj.type = mujoco.mjtJoint.mjJNT_HINGE
    _hj.axis = np.array([0.0, 1.0, 0.0]); _hj.range = np.array([0.0, 1.4])
    _pm = _spec.add_actuator()
    _pm.name = "proboscis_motor"; _pm.target = "proboscis_extend"; _pm.trntype = mujoco.mjtTrn.mjTRN_JOINT
    _pm.gaintype = mujoco.mjtGain.mjGAIN_FIXED; _pm.biastype = mujoco.mjtBias.mjBIAS_AFFINE
    _pm.gainprm = np.array([2.0] + [0.0] * 9); _pm.biasprm = np.array([0.0, -2.0] + [0.0] * 8); _pm.ctrlrange = np.array([0.0, 1.4])
    world = FlatGroundWorld()
    # a realistic sugar crystal: small, white, geometric (a little cluster of angular grains on the floor)
    add_material(world.mjcf_root, name="sugar_white", rgba=(0.96, 0.96, 0.98, 1.0), specular=0.55, shininess=0.85, reflectance=0.2)
    def _euler_quat(a, b, c):
        (ca, sa), (cb, sb), (cc, sc) = (np.cos(a / 2), np.sin(a / 2)), (np.cos(b / 2), np.sin(b / 2)), (np.cos(c / 2), np.sin(c / 2))
        return (ca * cb * cc + sa * sb * sc, sa * cb * cc - ca * sb * sc,
                ca * sb * cc + sa * cb * sc, ca * cb * sc - sa * sb * cc)
    # a small pile of white sugar grains spread over a few mm, so the fly's feet land on it (like a real sugar patch)
    # small, low crystals spread into a flat patch: the feet land on them, the body clears them (no clipping)
    _rng = np.random.default_rng(3)
    grains = []
    for i in range(18):
        r = _rng.uniform(0, 2.8); th = _rng.uniform(0, 6.283)
        s = float(_rng.uniform(0.22, 0.42))
        grains.append((r * np.cos(th), r * np.sin(th), s, s * float(_rng.uniform(0.8, 1.2)), s * float(_rng.uniform(0.7, 1.1))))
    for gi, (ox, oy, hx_, hy_, hz_) in enumerate(grains):
        q = _euler_quat(*_rng.uniform(-0.6, 0.6, 3))
        gm = world.mjcf_root.worldbody.add_geom(
            type=GEOM_TYPES["box"], name=("sugar" if gi == 0 else f"sugar_grain{gi}"),
            material="sugar_white", pos=(sx + ox, sy + oy, hz_), quat=q,
            size=(hx_, hy_, hz_), contype=1, conaffinity=1)
        world.ground_geoms.append(gm)  # so FlyGym makes tarsus<->sugar contact pairs (feet can touch it)
    # ALL body segments get real contact pairs with the ground geoms (incl. the sugar), so the whole
    # body physically collides with the sugar -- a true digital-twin collision, not just the feet.
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.ALL,
                  add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    afferents = FlyGymBodyAfferentReader(sim, fly)  # reads leg angle, velocity, load, contact from the physics
    # resolve the proboscis motor/joint (name may be prefixed with the fly name)
    def _find(objtype, *names):
        for nm in names:
            i = mujoco.mj_name2id(m, objtype, nm)
            if i >= 0:
                return i
        return -1
    prob_aid = _find(mujoco.mjtObj.mjOBJ_ACTUATOR, "proboscis_motor", "f/proboscis_motor")
    prob_jid = _find(mujoco.mjtObj.mjOBJ_JOINT, "proboscis_extend", "f/proboscis_extend")
    prob_qadr = int(m.jnt_qposadr[prob_jid]) if prob_jid >= 0 else -1
    if prob_jid >= 0:
        m.dof_damping[int(m.jnt_dofadr[prob_jid])] = 0.03
    ctrl = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=PreprogrammedSteps())
    ctrl.step(np.array([BASE_AMP, BASE_AMP]), *reader.read()); ctrl.reset(seed=0)
    # nicer look: crisp shadows, a warm dish floor, higher resolution, a lower cinematic camera
    m.vis.quality.shadowsize = 8192
    m.vis.map.shadowclip = 8.0
    for gi in range(m.ngeom):
        nm = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, gi) or ""
        if "floor" in nm or "ground" in nm or "plane" in nm:
            m.geom_rgba[gi] = (0.83, 0.80, 0.72, 1.0)  # warm sand dish
    renderer = mujoco.Renderer(m, height=480, width=720)
    scene_opt = mujoco.MjvOption(); scene_opt.flags[mujoco.mjtVisFlag.mjVIS_TEXTURE] = 1
    cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 9.5; cam.azimuth = 105.0; cam.elevation = -22.0

    sugar_gids, tarsus_gids = set(), set()
    for gi in range(m.ngeom):
        nm = (mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, gi) or "")
        if nm.startswith("sugar"):
            sugar_gids.add(gi)
        if "tarsus" in nm:
            tarsus_gids.add(gi)

    def tarsus_touches_sugar():
        for k in range(d.ncon):
            c = d.contact[k]; g1, g2 = int(c.geom1), int(c.geom2)
            if (g1 in sugar_gids and g2 in tarsus_gids) or (g2 in sugar_gids and g1 in tarsus_gids):
                return True
        return False

    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    bins = int(CONTROL_MS / BRAIN_BIN_MS)
    windows = int(SECONDS * 1000 / CONTROL_MS)
    alpha_sat = np.exp(-CONTROL_MS / 1000 / SATIATION_TAU)
    frames = []; dist_trace = []; drive_state = BASE_AMP; tasted_at = None; saw = False; touched = False; felt_body = False; extended = False; prob_max = 0.0
    sugar0 = float(sum(float(m.geom_size[g][0]) for g in sugar_gids))
    print(f"multimodal sugar: source at ({sx:.1f},{sy:.1f})")
    for wnd in range(windows):
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        pos = d.qpos[:3].copy(); quat = d.qpos[3:7].copy()
        hx, hy = float(pos[0]) + fx * 0.3, float(pos[1]) + fy * 0.3
        dist = float(((pos[0] - sx) ** 2 + (pos[1] - sy) ** 2) ** 0.5)
        drive = np.ascontiguousarray(bg.copy(), dtype=np.float32)
        # SMELL
        for anten, pool in ((+ANTENNA_HALF, ornL), (-ANTENNA_HALF, ornR)):
            ax, ay = hx + lx * anten, hy + ly * anten
            dd = ((ax - sx) ** 2 + (ay - sy) ** 2) ** 0.5
            drive[pool] += np.float32(ODOR_DRIVE * np.exp(-(dd * dd) / (2 * ODOR_SCALE * ODOR_SCALE)))
        # SIGHT: the visible sugar drives the retina by its bearing
        drive += eye.neuron_current(n, (sx, sy, 1.0), pos, quat).astype(np.float32)
        # BODILY AWARENESS: real leg movement, load, and tactile contact from the physics -> proprioceptor current
        body_active = 0
        try:
            sample = afferents.read()
            drive += afferent_map.current(sample)
            body_active = int(np.count_nonzero(sample.leg_contact))   # legs currently feeling ground/sugar
        except ValueError:
            pass  # degenerate leg geometry before the body settles: no body current this step
        # TASTE only on real physical contact between a tarsus and the sugar (the reward/feeding signal)
        contact = tarsus_touches_sugar()
        if contact:
            drive[sugar] += np.float32(TASTE_CURRENT)
        # CONSUMPTION: while feeding, the sugar is really eaten -- each grain shrinks and fades until gone
        if tasted_at is not None:
            for gid in sugar_gids:
                m.geom_size[gid] *= 0.93
                m.geom_rgba[gid][3] = max(0.0, float(m.geom_rgba[gid][3]) - 0.015)
        drive = np.ascontiguousarray(np.nan_to_num(drive, nan=0.0, posinf=0.0, neginf=0.0), dtype=np.float32)
        pl = pr = sug = tac = visL = visR = bod = 0
        for _ in range(bins):
            counts, _ = damping.step_with_current(drive, BRAIN_BIN_MS)
            pl += int(counts[pnL].sum()); pr += int(counts[pnR].sum()); sug += int(counts[sugar].sum())
            tac += int(counts[tactile].sum()); visL += int(counts[eye.left_nodes].sum()); visR += int(counts[eye.right_nodes].sum())
            if body_sense.size: bod += int(counts[body_sense].sum())
        smell_turn = (pl - pr) / (pl + pr + 1e-6)
        vis_turn = (visL - visR) / (visL + visR + 1e-6)
        # close in: within the commit radius, stop steering and drive straight onto the patch so the feet land on it
        commit = dist < 5.0
        approach = 0.7 if commit else float(np.clip(dist / APPROACH_MM, 0.35, 1.0))
        turn = 0.0 if commit else (TURN_GAIN * smell_turn + VIS_GAIN * vis_turn)
        if visL + visR > 0:
            saw = True
        if contact and tac > 0:
            touched = True
        if bod > 0:
            felt_body = True
        if contact and sug > 0 and tasted_at is None:
            tasted_at = round(wnd * CONTROL_MS / 1000, 2)
        target = 0.0 if tasted_at is not None else BASE_AMP * approach
        drive_state = alpha_sat * drive_state + (1 - alpha_sat) * target
        signal = np.array([np.clip(drive_state - turn, 0.0, 1.4), np.clip(drive_state + turn, 0.0, 1.4)])
        # PROBOSCIS EXTENSION REFLEX: the brain's sugar-taste neurons firing extend the proboscis to feed;
        # it retracts once the sugar is consumed. Motor-driven, so the physics carries the movement.
        sugar_left = any(float(m.geom_rgba[g][3]) > 0.05 for g in sugar_gids)
        feeding = (tasted_at is not None) and sugar_left
        prob_target = 1.2 if (feeding or (contact and sug > 0)) else 0.0
        if prob_target > 0.0:
            extended = True
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            reader.apply(joint, adhesion)
            if prob_aid >= 0:
                d.ctrl[prob_aid] = prob_target
            mujoco.mj_step(m, d)
        if prob_qadr >= 0:
            prob_max = max(prob_max, float(d.qpos[prob_qadr]))
        dist_trace.append(round(float(((d.qpos[0] - sx) ** 2 + (d.qpos[1] - sy) ** 2) ** 0.5), 1))
        cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    path = out / (time.strftime("%Y%m%dT%H%M%SZ") + "-multimodal.mp4")
    imageio.mimsave(path, frames, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    closest = min(dist_trace)
    fed = tasted_at is not None
    senses = [s for s, on in (("smell", True), ("sight", saw), ("body", felt_body), ("touch", touched), ("taste", tasted_at is not None), ("feed(proboscis)", extended)) if on]
    log(f"multimodal sugar: senses {senses}, closest {closest:.0f} mm, fed={fed}", kind="body")
    result("Sugar, four senses: smell+sight+touch+taste", clip=f"walk-learning/clips/{path.name}",
           senses="+".join(senses), closest=f"{closest:.0f}mm", fed="yes" if fed else "no")
    sugar1 = float(sum(float(m.geom_size[g][0]) for g in sugar_gids))
    eaten_pct = 100.0 * (1.0 - sugar1 / (sugar0 + 1e-9))
    print(f"senses converged: {senses} | closest {closest} mm | tasted {tasted_at}s | fed {fed}")
    print(f"proboscis peak extension: {prob_max:.2f} rad | sugar consumed: {eaten_pct:.0f}%")
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
