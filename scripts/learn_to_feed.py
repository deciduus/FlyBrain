"""Learn to feed with a real proboscis reach and an energy budget.

Rebuilt after the critic pass + a clipping diagnosis. The earlier version faked the
vertical reach with a deep knee "crouch", which (a) clipped the hind leg into the
body and (b) coupled reach to posture so it was fragile. Fix, grounded in anatomy:
the fly reaches DOWN with its proboscis, not its body. Two added joints -- a
rostrum lift (Schwarz 2017 step 1, "rostrum lifting") and the haustellum fold
(step 2) -- drop the distal proboscis from ~0.86 mm to ~0.45 mm and make real
physical contact with floor food while the body stays fully upright. No crouch,
no clipping.

Energy budget (unchanged): an internal reserve drains by basal metabolism + movement
cost, and rises only while really, upright-ly feeding, by a graded ingestion rate
that saturates as a crop fills (meal termination). Reward = net energy over the
episode. Hunger, crop fill and uprightness are policy features.

Honest scope: gait is still the innate CPG (not learned); the connectome brain is
not yet in this loop (features are ground-truth food geometry -- staged next);
energy units and the proboscis range are declared interface parameters pending
grounding (CAFE intake Diegelmann 2017 JoVE doi:10.3791/55024; proboscis kinematics
Schwarz 2017 eLife doi:10.7554/eLife.19892).

Run:  .runtime/flygym/Scripts/python.exe scripts/learn_to_feed.py [check|train]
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
DT = CONTROL_MS / 1000.0
EPISODE_S = 2.6
FOOD_HALF = 0.22          # floor mound, top ~0.44 mm = the proboscis reach height
BEARING_MAX = 0.5
NEAR, FAR = 3.0, 5.5
BASE_AMP = 1.0
UPRIGHT_MIN = 0.6
LIFT_RANGE = -1.4         # rostrum-lift target when fully extended (negative = distal proboscis down)
STANCE_DEADBAND = 0.12    # below this walk drive, stop-and-stance: freeze legs + grip (walk-OFF/brake reflex)
_ALL_GRIP = np.ones(6, dtype=bool)

# Energy budget (declared interface parameters, to be grounded before calibration claims)
E0 = 10.0
BASAL_COST = 0.25
MOVE_COST = 0.5
INTAKE_RATE = 6.0
CROP_CAP = 6.0
DIGEST_RATE = 0.7
SETPOINT = E0

POP = 10
GENS = 12
SIGMA = 0.35
LR = 0.25
SEED_TASKS = 2
NFEAT = 7                 # forward, lateral, extended, gap, hunger, crop_fill, up_z
NACT = 3                  # turn, amp, proboscis
NPARAM = NACT * NFEAT + NACT   # 24


def _heading(quat):
    w, x, y, z = quat
    fx = 1 - 2 * (y * y + z * z); fy = 2 * (x * y + w * z)
    n = (fx * fx + fy * fy) ** 0.5 + 1e-9
    return (fx / n, fy / n), (-fy / n, fx / n)


def _build(mujoco, food_xy):
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym.utils.mjcf import GEOM_TYPES, add_material
    from flygym_demo.complex_terrain import make_locomotion_fly, PreprogrammedSteps
    from flybrain.controller import FastHybridTurningController, FastObservationReader

    def motor(spec, name, target, lo, hi, gain):
        a = spec.add_actuator(); a.name = name; a.target = target; a.trntype = mujoco.mjtTrn.mjTRN_JOINT
        a.gaintype = mujoco.mjtGain.mjGAIN_FIXED; a.biastype = mujoco.mjtBias.mjBIAS_AFFINE
        a.gainprm = np.array([gain] + [0.0] * 9); a.biasprm = np.array([0.0, -gain] + [0.0] * 8); a.ctrlrange = np.array([lo, hi])

    fly = make_locomotion_fly(name="f", add_adhesion=True)
    spec = fly.mjcf_root
    jr = spec.body("c_rostrum").add_joint(); jr.name = "rostrum_lift"; jr.type = mujoco.mjtJoint.mjJNT_HINGE
    jr.axis = np.array([0.0, 1.0, 0.0]); jr.range = np.array([LIFT_RANGE, 0.0])
    motor(spec, "rostrum_motor", "rostrum_lift", LIFT_RANGE, 0.0, 1.5)
    jh = spec.body("c_haustellum").add_joint(); jh.name = "proboscis_extend"; jh.type = mujoco.mjtJoint.mjJNT_HINGE
    jh.axis = np.array([0.0, 1.0, 0.0]); jh.range = np.array([0.0, 1.4])
    motor(spec, "proboscis_motor", "proboscis_extend", 0.0, 1.4, 1.5)
    for b in ("c_rostrum", "c_haustellum"):
        for g in spec.body(b).geoms:
            g.contype = 2; g.conaffinity = 2

    world = FlatGroundWorld()
    add_material(world.mjcf_root, name="sugar_white", rgba=(0.96, 0.96, 0.98, 1.0), specular=0.55, shininess=0.85, reflectance=0.2)
    world.mjcf_root.worldbody.add_geom(type=GEOM_TYPES["box"], name="food", material="sugar_white",
                                       pos=(food_xy[0], food_xy[1], FOOD_HALF), size=(FOOD_HALF, FOOD_HALF, FOOD_HALF),
                                       contype=2, conaffinity=2)
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY, add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    reader = FastObservationReader(sim, fly)
    ctrl = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=PreprogrammedSteps())
    ctrl.step(np.array([BASE_AMP, BASE_AMP]), *reader.read()); ctrl.reset(seed=0)
    for jn in ("f/rostrum_lift", "f/proboscis_extend"):     # damping to keep the light proboscis stable
        j = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, jn)
        m.dof_damping[int(m.jnt_dofadr[j])] = 0.05
    ar = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, "f/rostrum_motor")
    ae = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, "f/proboscis_motor")
    fgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "food")
    rgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "f/c_haustellum")   # distal proboscis
    return sim, m, d, reader, ctrl, ar, ae, fgid, rgid


def rollout(params, food_xy, mujoco, record=False, renderer_hw=(360, 480), e_init=E0):
    W = params[:NACT * NFEAT].reshape(NACT, NFEAT); b = params[NACT * NFEAT:]
    sim, m, d, reader, ctrl, ar, ae, fgid, rgid = _build(mujoco, food_xy)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    windows = int(EPISODE_S * 1000 / CONTROL_MS)
    fx0, fy0 = food_xy
    start = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    best_h = start; frames = []
    E = e_init; crop = 0.0; ate = 0.0; contact_windows = 0
    arrest = 1.0; prev_touched = False   # feeding-arrest reflex: sugar contact stops locomotion (grounded)
    last_joint = None                    # last CPG leg targets, frozen during stop-and-stance
    jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "f/proboscis_extend"); qa = m.jnt_qposadr[jid]
    renderer = cam = None
    if record:
        renderer = mujoco.Renderer(m, height=renderer_hw[0], width=renderer_hw[1])
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 8.0; cam.azimuth = 110.0; cam.elevation = -18.0
    for _ in range(windows):
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        px, py = float(d.qpos[0]), float(d.qpos[1])
        rx, ry = fx0 - px, fy0 - py
        forward = rx * fx + ry * fy
        lateral = rx * lx + ry * ly
        rz = float(d.geom_xpos[rgid][2]); gap = rz - 2 * FOOD_HALF
        ext = float(d.qpos[qa]) / 1.4
        qw, qx, qy, qz = d.qpos[3:7]; up_z = 1.0 - 2.0 * (qx * qx + qy * qy)
        hunger = (SETPOINT - E) / E0
        crop_fill = crop / CROP_CAP
        feat = np.array([forward, lateral, ext, gap, hunger, crop_fill, up_z], dtype=np.float64)
        act = np.tanh(W @ feat + b)
        turn = float(act[0]); amp = float(0.5 * (act[1] + 1.0)); prob = float(0.5 * (act[2] + 1.0))  # 0..1
        # feeding-arrest reflex: while in food contact, locomotor drive fades to 0 so the fly stops and holds
        arrest = arrest * 0.6 if prev_touched else min(1.0, arrest + 0.15)
        signal = np.array([np.clip((BASE_AMP * amp - turn) * arrest, 0.0, 1.4),
                           np.clip((BASE_AMP * amp + turn) * arrest, 0.0, 1.4)])
        touched = False
        drive_mag = 0.5 * (signal[0] + signal[1])
        for _ in range(body_steps):
            if drive_mag < STANCE_DEADBAND and last_joint is not None:
                reader.apply(last_joint, _ALL_GRIP)     # stop-and-stance: frozen legs, all grip (no buzz, no coast)
            else:
                joint, adhesion = ctrl.step(signal, *reader.read())
                last_joint = joint.copy()
                reader.apply(joint, adhesion)
            d.ctrl[ae] = prob * 1.4                # haustellum fold
            d.ctrl[ar] = prob * LIFT_RANGE         # rostrum lift (distal proboscis down)
            mujoco.mj_step(m, d)
            for kk in range(d.ncon):
                c = d.contact[kk]
                if int(c.geom1) == fgid or int(c.geom2) == fgid:
                    touched = True
        hxy = d.geom_xpos[rgid][:2]
        best_h = min(best_h, float(((hxy[0] - fx0) ** 2 + (hxy[1] - fy0) ** 2) ** 0.5))
        effort = amp + abs(turn) + 0.3 * prob
        cost = (BASAL_COST + MOVE_COST * effort) * DT
        intake = 0.0
        if touched and up_z > UPRIGHT_MIN and crop < CROP_CAP:
            intake = INTAKE_RATE * (1.0 - crop / CROP_CAP) * DT
            crop += intake; ate += intake; contact_windows += 1
        crop = max(0.0, crop - DIGEST_RATE * DT)
        E = E - cost + intake
        prev_touched = touched
        if record:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    reward = (E - e_init) + 0.2 * (start - best_h)
    return reward, {"ate": ate, "E": E, "crop": crop, "contacts": contact_windows}, frames


def evaluate(params, mujoco, rng):
    rs = []; ate = 0.0
    for _ in range(SEED_TASKS):
        ang = rng.uniform(-BEARING_MAX, BEARING_MAX); dist = rng.uniform(NEAR, FAR)
        food = (dist * np.cos(ang), dist * np.sin(ang))
        r, info, _ = rollout(params, food, mujoco, e_init=E0)
        rs.append(r); ate += info["ate"]
    return float(np.mean(rs)), ate


def main() -> int:
    import mujoco
    mode = sys.argv[1] if len(sys.argv) > 1 else "train"
    hand = np.zeros(NPARAM)
    hand[NACT * NFEAT + 1] = 1.2     # amp bias (walk forward)
    hand[NACT * NFEAT + 2] = 2.0     # proboscis bias (extend)
    if mode == "check":
        rr, ra = evaluate(np.zeros(NPARAM), mujoco, np.random.default_rng(1))
        hr, ha = evaluate(hand, mujoco, np.random.default_rng(1))
        print(f"solvability: random net-energy {rr:.2f} ate {ra:.2f} | hand net-energy {hr:.2f} ate {ha:.2f}")
        return 0

    theta = np.zeros(NPARAM); rng = np.random.default_rng(0)
    for g in range(GENS):
        eps = rng.standard_normal((POP, NPARAM))
        rewards = np.zeros(2 * POP)
        for i in range(POP):
            rewards[2 * i], _ = evaluate(theta + SIGMA * eps[i], mujoco, np.random.default_rng(1000 + g))
            rewards[2 * i + 1], _ = evaluate(theta - SIGMA * eps[i], mujoco, np.random.default_rng(1000 + g))
        adv = np.array([rewards[2 * i] - rewards[2 * i + 1] for i in range(POP)])
        grad = (eps * (adv / (adv.std() + 1e-8))[:, None]).mean(axis=0)
        theta = theta + LR * grad
        print(f"gen {g:02d}: mean {rewards.mean():.2f} best {rewards.max():.2f}")
    np.save(ROOT / "outputs/walk-learning/feed_theta.npy", theta)
    food = (5.0 * np.cos(0.3), 5.0 * np.sin(0.3))
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    stamp = time.strftime("%Y%m%dT%H%M%SZ")
    r0, i0, f0 = rollout(np.zeros(NPARAM), food, mujoco, record=True)
    p0 = out / (stamp + "-feed-untrained.mp4"); imageio.mimsave(p0, f0, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    r1, i1, f1 = rollout(theta, food, mujoco, record=True)
    p1 = out / (stamp + "-feed-trained.mp4"); imageio.mimsave(p1, f1, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    print(f"UNTRAINED net-energy {r0:.2f} ate {i0['ate']:.2f} -> {p0.name}")
    print(f"TRAINED   net-energy {r1:.2f} ate {i1['ate']:.2f} -> {p1.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
