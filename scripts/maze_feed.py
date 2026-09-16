"""Puzzle to feed: the fly must detour around a barrier wall to reach the sugar.

A step up from a straight approach: the food sits BEHIND a wall, so a direct line
fails. The fly gets antennal-style wall FEELERS -- three short rays from the head
(left/centre/right) returning distance to the wall -- and must LEARN to head toward
the food but route around the barrier's end, then stop and feed. Grounded pieces
carried over from scripts/learn_to_feed.py: the innate CPG gait, the rostrum-lift
proboscis reach, the feeding-arrest + soft-grip stop, and the internal ENERGY budget
(metabolism + movement cost drain, graded ingestion, crop satiation). Reward is net
energy over the episode -- reaching and eating is the only way to end ahead.

The feelers are a declared antennal-mechanosensation stand-in (wall proximity); the
food bearing/distance are still ground-truth (brain-in-the-loop is staged separately).
A reactive linear policy is the baseline; if it cannot solve the detour, that is the
signal to move to the actor-critic learner (see the development roadmap).

Run:  .runtime/flygym/Scripts/python.exe scripts/maze_feed.py [check|train]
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
EPISODE_S = 4.0           # detour then feed
FOOD_HALF = 0.22
WALL_X = 2.6              # barrier position; spans y in +/- WALL_HALF_Y
WALL_HALF_Y = 1.6
BASE_AMP = 1.0
UPRIGHT_MIN = 0.6
LIFT_RANGE = -1.4
STANCE_DEADBAND = 0.12
WHISK_MAX = 5.5           # feeler range (mm), normalization -- longer reach to catch the wall sooner
WHISK_ANGLES = (0.9, 0.0, -0.9)   # left, centre, right (rad) -- wider spread to sense the wall's edges
_ALL_GRIP = np.ones(6, dtype=bool)
_MASK = np.array([0, 0, 0, 0, 1, 0], dtype=np.uint8)   # raycast tests only group 4 (the wall)

E0 = 10.0
BASAL_COST = 0.25
MOVE_COST = 0.5
INTAKE_RATE = 6.0
CROP_CAP = 6.0
DIGEST_RATE = 0.7
SETPOINT = E0

POP = 14
GENS = 20
SIGMA = 0.3
LR = 0.2
SEED_TASKS = 2
NFEAT = 11                # + bump: the fly FEELS wall contact (mechanosensation), learns via energy consequence
NHID = 16                 # hidden layer: gives the nonlinearity to represent the detour rule
NACT = 3                  # turn, amp, proboscis
NPARAM = NFEAT * NHID + NHID + NHID * NACT + NACT   # 227


def _policy(params, feat):
    i = 0
    W1 = params[i:i + NFEAT * NHID].reshape(NHID, NFEAT); i += NFEAT * NHID
    b1 = params[i:i + NHID]; i += NHID
    W2 = params[i:i + NHID * NACT].reshape(NACT, NHID); i += NHID * NACT
    b2 = params[i:i + NACT]
    h = np.tanh(W1 @ feat + b1)
    return np.tanh(W2 @ h + b2)


def _heading(quat):
    w, x, y, z = quat
    fx = 1 - 2 * (y * y + z * z); fy = 2 * (x * y + w * z)
    n = (fx * fx + fy * fy) ** 0.5 + 1e-9
    return (fx / n, fy / n), (-fy / n, fx / n)


def _build(mujoco, food_xy, wall_half_y=WALL_HALF_Y):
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
    add_material(world.mjcf_root, name="wall", rgba=(0.20, 0.45, 0.95, 1.0))   # vivid blue wall (readable)
    barrier = world.mjcf_root.worldbody.add_geom(type=GEOM_TYPES["box"], name="barrier", material="wall",
                                                 pos=(WALL_X, 0.0, 1.0), size=(0.25, wall_half_y, 1.0),
                                                 contype=1, conaffinity=1, group=4)
    world.ground_geoms.append(barrier)
    world.mjcf_root.worldbody.add_geom(type=GEOM_TYPES["box"], name="food", material="sugar_white",
                                       pos=(food_xy[0], food_xy[1], FOOD_HALF), size=(FOOD_HALF, FOOD_HALF, FOOD_HALF),
                                       contype=2, conaffinity=2)
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.ALL, add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    for jn in ("f/rostrum_lift", "f/proboscis_extend"):     # damp the light proboscis joints (fixes qacc blow-ups)
        j = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, jn)
        m.dof_damping[int(m.jnt_dofadr[j])] = 0.15
    for gi in range(m.ngeom):                                # warm sand floor for a readable scene (not all grey)
        nm = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, gi) or ""
        if "floor" in nm or "ground" in nm or "plane" in nm:
            m.geom_rgba[gi] = (0.82, 0.78, 0.68, 1.0)
    reader = FastObservationReader(sim, fly)
    ctrl = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=PreprogrammedSteps())
    ctrl.step(np.array([BASE_AMP, BASE_AMP]), *reader.read()); ctrl.reset(seed=0)
    ar = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, "f/rostrum_motor")
    ae = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, "f/proboscis_motor")
    fgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "food")
    rgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "f/c_haustellum")
    head = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, "f/c_head")
    return sim, m, d, reader, ctrl, ar, ae, fgid, rgid, head


def _whiskers(mujoco, m, d, head, fxy, lxy):
    fx, fy = fxy; lx, ly = lxy
    hx, hy, hz = d.xpos[head]
    out = []
    gid = np.array([-1], np.int32)
    for ang in WHISK_ANGLES:
        dx = fx * np.cos(ang) + lx * np.sin(ang)
        dy = fy * np.cos(ang) + ly * np.sin(ang)
        dirv = np.array([dx, dy, 0.0]); dirv /= (np.linalg.norm(dirv) + 1e-9)
        dist = mujoco.mj_ray(m, d, np.array([hx, hy, hz]), dirv, _MASK, 1, -1, gid)
        out.append(WHISK_MAX if dist < 0 else min(dist, WHISK_MAX))
    return out


def rollout(params, food_xy, mujoco, record=False, renderer_hw=(360, 520), e_init=E0):
    sim, m, d, reader, ctrl, ar, ae, fgid, rgid, head = _build(mujoco, food_xy)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    windows = int(EPISODE_S * 1000 / CONTROL_MS)
    fx0, fy0 = food_xy
    start = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    best_h = start; frames = []
    E = e_init; crop = 0.0; ate = 0.0; contact_windows = 0
    arrest = 1.0; prev_touched = False
    jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "f/proboscis_extend"); qa = m.jnt_qposadr[jid]
    renderer = cam = None
    if record:
        renderer = mujoco.Renderer(m, height=renderer_hw[0], width=renderer_hw[1])
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 12.0; cam.azimuth = 90.0; cam.elevation = -55.0
        cam.lookat[:] = (3.0, 0.0, 0.0)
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
        wl, wc, wr = _whiskers(mujoco, m, d, head, (fx, fy), (lx, ly))
        feat = np.array([forward, lateral, ext, gap, hunger, crop_fill, up_z,
                         wl / WHISK_MAX, wc / WHISK_MAX, wr / WHISK_MAX, 0.0], dtype=np.float64)  # bump sense: 0 here (legacy ES path; SB3 env wires it live)
        act = _policy(params, feat)
        turn = float(act[0]); amp = float(0.5 * (act[1] + 1.0)); prob = float(0.5 * (act[2] + 1.0))
        arrest = arrest * 0.6 if prev_touched else min(1.0, arrest + 0.15)
        signal = np.array([np.clip((BASE_AMP * amp - turn) * arrest, 0.0, 1.4),
                           np.clip((BASE_AMP * amp + turn) * arrest, 0.0, 1.4)])
        touched = False
        drive_mag = 0.5 * (signal[0] + signal[1])
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            if drive_mag < STANCE_DEADBAND:
                adhesion = _ALL_GRIP
            reader.apply(joint, adhesion)
            d.ctrl[ae] = prob * 1.4; d.ctrl[ar] = prob * LIFT_RANGE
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
            cam.lookat[:] = (0.5 * (px + fx0), 0.5 * (py + fy0), 0.0)
            renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    reward = (E - e_init) + 0.2 * (start - best_h)
    return reward, {"ate": ate, "E": E, "contacts": contact_windows}, frames


def _food_behind_wall(rng):
    # food behind the barrier, within its shadow so a straight line is blocked
    fx = rng.uniform(WALL_X + 1.4, WALL_X + 2.6)
    fy = rng.uniform(-0.9, 0.9)
    return (fx, fy)


def evaluate(params, mujoco, rng):
    rs = []; ate = 0.0
    for _ in range(SEED_TASKS):
        food = _food_behind_wall(rng)
        r, info, _ = rollout(params, food, mujoco, e_init=E0)
        rs.append(r); ate += info["ate"]
    return float(np.mean(rs)), ate


def main() -> int:
    import mujoco
    mode = sys.argv[1] if len(sys.argv) > 1 else "train"
    hand = np.zeros(NPARAM)
    hand[NACT * NFEAT + 1] = 1.0     # amp bias
    hand[NACT * NFEAT + 2] = 2.0     # proboscis bias
    # crude detour heuristic wired into the linear map: steer by lateral bearing (feat[1]) and open away from centre feeler (feat[8])
    hand[1] = -1.2       # turn responds to lateral food offset
    if mode == "check":
        rng = np.random.default_rng(2)
        rr, ra = evaluate(np.zeros(NPARAM), mujoco, np.random.default_rng(2))
        hr, ha = evaluate(hand, mujoco, np.random.default_rng(2))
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
    np.save(ROOT / "outputs/walk-learning/maze_theta.npy", theta)
    food = (4.6, 0.4)
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    stamp = time.strftime("%Y%m%dT%H%M%SZ")
    r0, i0, f0 = rollout(np.zeros(NPARAM), food, mujoco, record=True)
    p0 = out / (stamp + "-maze-untrained.mp4"); imageio.mimsave(p0, f0, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    r1, i1, f1 = rollout(theta, food, mujoco, record=True)
    p1 = out / (stamp + "-maze-trained.mp4"); imageio.mimsave(p1, f1, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    print(f"UNTRAINED net-energy {r0:.2f} ate {i0['ate']:.2f} -> {p0.name}")
    print(f"TRAINED   net-energy {r1:.2f} ate {i1['ate']:.2f} -> {p1.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
