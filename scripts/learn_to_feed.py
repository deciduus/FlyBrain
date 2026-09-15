"""Learn to feed under an ENERGY BUDGET: move costs energy, eating is a process.

v2, addressing the critic pass (docs/research/2026-09-14-critic-synthesis.md).
What changed from the contact-bonus version:
- An internal energy reserve E. Every step E drains by a basal metabolic cost plus
  a movement cost proportional to actuator effort (so circling is no longer free --
  conservation of energy is now a pressure). E rises only while the fly is really,
  upright-ly feeding, by a graded ingestion rate that saturates as the crop fills.
- Feeding is a PROCESS, not a switch: ingestion integrates over time and stops when
  the crop is full (meal termination), so a graze yields almost nothing.
- Reward is per-step and homeostatic: the net energy change (intake minus costs)
  summed over the episode. No +5/-12/contact-count magic numbers; balance falls out
  of the budget (a topple ends ingestion and wastes movement energy).
- Hunger (energy deficit), crop fill, and body uprightness are policy FEATURES, so
  foraging is driven by internal need, not unconditional.

Honest scope (see critic synthesis for the full ledger): the gait is still the
innate CPG (NOT learned); the connectome brain is not yet in this loop (features are
ground-truth food geometry -- staged next); the vertical reach still uses a capped
learned body lean because the rostrum-lift joint's geometry needs dedicated work.
Energy units are declared interface parameters pending grounding to respirometry /
CAFE-intake numbers (Diegelmann 2017 JoVE doi:10.3791/55024 for intake methodology).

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
EPISODE_S = 6.0          # long enough to live a hunger->eat->full->hungry cycle
FOOD_HALF = 0.30
BEARING_MAX = 0.5
NEAR, FAR = 3.0, 5.5
BASE_AMP = 1.0
KNEE = [5, 12, 19, 26, 33, 40]
FRONT_KNEE = [5, 26]
HIND_KNEE = [19, 40]
CROUCH_MAX = 0.45        # shallower lean so the hind leg no longer folds into the body (less clipping)
PITCH_MAX = 0.4
UPRIGHT_MIN = 0.6

# --- Energy budget (declared interface parameters, to be grounded to respirometry /
# CAFE intake before any calibrated claim). Units: arbitrary "energy" for now.
E0 = 10.0                 # starting reserve
BASAL_COST = 0.25         # per second, resting metabolism (drains even when still)
MOVE_COST = 0.5           # per second, times actuator effort (locomotor + postural work)
INTAKE_RATE = 6.0         # per second, ingestion into an empty crop while feeding upright
CROP_CAP = 6.0            # energy the crop holds before it is full (meal termination)
DIGEST_RATE = 0.7         # per second, crop empties (absorption) -> frees capacity so hunger can return
SETPOINT = E0             # homeostatic target reserve

POP = 8
GENS = 10
SIGMA = 0.35
LR = 0.25
SEED_TASKS = 1
NFEAT = 7                 # forward, lateral, extended, gap, hunger, crop_fill, up_z
NACT = 5                  # turn, amp, proboscis, crouch, pitch
NPARAM = NACT * NFEAT + NACT   # 40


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

    fly = make_locomotion_fly(name="f", add_adhesion=True)
    spec = fly.mjcf_root
    h = spec.body("c_haustellum")
    je = h.add_joint(); je.name = "proboscis_extend"; je.type = mujoco.mjtJoint.mjJNT_HINGE
    je.axis = np.array([0.0, 1.0, 0.0]); je.range = np.array([0.0, 1.4])
    a = spec.add_actuator(); a.name = "proboscis_motor"; a.target = "proboscis_extend"; a.trntype = mujoco.mjtTrn.mjTRN_JOINT
    a.gaintype = mujoco.mjtGain.mjGAIN_FIXED; a.biastype = mujoco.mjtBias.mjBIAS_AFFINE
    a.gainprm = np.array([2.0] + [0.0] * 9); a.biasprm = np.array([0.0, -2.0] + [0.0] * 8); a.ctrlrange = np.array([0.0, 1.4])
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
    ae = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, "f/proboscis_motor")
    fgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "food")
    rgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "f/c_rostrum")
    return sim, m, d, reader, ctrl, ae, fgid, rgid


def rollout(params, food_xy, mujoco, record=False, renderer_hw=(360, 480), e_init=E0):
    W = params[:NACT * NFEAT].reshape(NACT, NFEAT); b = params[NACT * NFEAT:]
    sim, m, d, reader, ctrl, ae, fgid, rgid = _build(mujoco, food_xy)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    windows = int(EPISODE_S * 1000 / CONTROL_MS)
    fx0, fy0 = food_xy
    start = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    best_h = start; frames = []
    E = e_init; crop = 0.0; ate = 0.0; contact_windows = 0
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
        turn = float(act[0]); amp = float(0.5 * (act[1] + 1.0)); prob = float(0.5 * (act[2] + 1.0) * 1.4)
        crouch = float(0.5 * (act[3] + 1.0) * CROUCH_MAX); pitch = float(act[4] * PITCH_MAX)
        signal = np.array([np.clip(BASE_AMP * amp - turn, 0.0, 1.4), np.clip(BASE_AMP * amp + turn, 0.0, 1.4)])
        touched = False
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            joint = joint.copy()
            for k in KNEE:
                joint[k] += crouch
            for k in FRONT_KNEE:
                joint[k] += pitch
            for k in HIND_KNEE:
                joint[k] -= pitch
            reader.apply(joint, adhesion); d.ctrl[ae] = prob; mujoco.mj_step(m, d)
            for kk in range(d.ncon):
                c = d.contact[kk]
                if int(c.geom1) == fgid or int(c.geom2) == fgid:
                    touched = True
        rostrum_xy = d.geom_xpos[rgid][:2]
        best_h = min(best_h, float(((rostrum_xy[0] - fx0) ** 2 + (rostrum_xy[1] - fy0) ** 2) ** 0.5))
        # --- ENERGY BUDGET this window ---
        effort = amp + abs(turn) + crouch + abs(pitch) + 0.3 * prob   # actuator work proxy
        cost = (BASAL_COST + MOVE_COST * effort) * DT
        intake = 0.0
        if touched and up_z > UPRIGHT_MIN and crop < CROP_CAP:        # real, upright feeding = a process
            intake = INTAKE_RATE * (1.0 - crop / CROP_CAP) * DT
            crop += intake; ate += intake; contact_windows += 1
        crop = max(0.0, crop - DIGEST_RATE * DT)                       # digestion empties the crop over time
        E = E - cost + intake
        if record:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    # homeostatic return: net energy change over life, plus a small search shaping (declared learning aid)
    reward = (E - e_init) + 0.2 * (start - best_h)
    return reward, {"ate": ate, "E": E, "crop": crop, "contacts": contact_windows}, frames


def evaluate(params, mujoco, rng):
    rs = []; ate = 0.0
    for _ in range(SEED_TASKS):
        ang = rng.uniform(-BEARING_MAX, BEARING_MAX); dist = rng.uniform(NEAR, FAR)
        food = (dist * np.cos(ang), dist * np.sin(ang))
        e_init = float(rng.uniform(0.4 * E0, E0))     # start at varied hunger so eat-when-hungry is learned
        r, info, _ = rollout(params, food, mujoco, e_init=e_init)
        rs.append(r); ate += info["ate"]
    return float(np.mean(rs)), ate


def main() -> int:
    import mujoco
    mode = sys.argv[1] if len(sys.argv) > 1 else "train"
    hand = np.zeros(NPARAM)
    # hand policy: walk forward (amp), extend proboscis, crouch+pitch down -- to prove eating is reachable
    hand[NACT * NFEAT + 1] = 1.5     # amp bias
    hand[NACT * NFEAT + 2] = 2.0     # proboscis bias
    hand[NACT * NFEAT + 3] = 2.0     # crouch bias
    hand[NACT * NFEAT + 4] = 0.8     # pitch bias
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
