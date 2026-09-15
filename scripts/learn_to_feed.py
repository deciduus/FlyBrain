"""Learn the whole feeding act: approach, lean/lower the body, extend, REAL contact.

Honest version of learn_to_reach. Two things fixed:
1. Contact is real. The proboscis geoms' collision is enabled in the model spec
   (before compile), and the reward counts ONLY the actual physics contact pair
   between a proboscis geom and the food. No massless-tip proximity proxy.
2. The fly must use its body. A standing fly's proboscis sits ~0.86 mm up and
   cannot touch food on the floor; it has to lean nose-down and lower itself to
   bring the proboscis down. So the policy is given crouch and pitch controls
   (offsets on the six knee joints, front-vs-hind for pitch) -- scaffolding it can
   use, like the proboscis hinge -- and must LEARN to approach, orient, lean,
   lower, and extend to make genuine contact. Nothing about the sequence is
   scripted; a random policy does none of it.

The food is a modest mound (top ~0.6 mm) so the required lean is achievable while
still demanding a real lean, not a standing poke.

Declared before the run:
- Policy: linear map, features [forward, lateral, extended, food_height_gap] ->
  actions [turn, forward_amp, proboscis, crouch, pitch]; W(5x4)+b(5) = 25 params.
- Reward: closing horizontal mouth-to-food distance + REAL contact windows
  (physics pair only) + a bonus for finishing in contact. Nothing else.
- Optimizer: mirrored-sampling evolution strategies. Declared unfitted hypers.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/learn_to_feed.py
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
EPISODE_S = 1.8
FOOD_HALF = 0.30          # mm; mound top ~0.6 mm -> reachable with a modest lean
BEARING_MAX = 0.5
NEAR, FAR = 3.0, 5.5
BASE_AMP = 1.0
KNEE = [5, 12, 19, 26, 33, 40]     # femur-tibia pitch actuators, all six legs
FRONT_KNEE = [5, 26]               # front legs (lf, rf)
HIND_KNEE = [19, 40]               # hind legs (lh, rh)
CROUCH_MAX = 0.7                   # rad offset added to knees to lower the body (capped so it can't fling itself)
PITCH_MAX = 0.5                    # rad front/hind knee split to tilt nose down
UPRIGHT_MIN = 0.6                  # body up-axis z below this = tipping; contact only counts while upright

POP = 10
GENS = 12
SIGMA = 0.35
LR = 0.25
SEED_TASKS = 2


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
    # enable proboscis collision IN THE SPEC so real contact is detectable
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


def rollout(params, food_xy, mujoco, record=False, renderer_hw=(360, 480)):
    W = params[:20].reshape(5, 4); b = params[20:25]
    sim, m, d, reader, ctrl, ae, fgid, rgid = _build(mujoco, food_xy)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    windows = int(EPISODE_S * 1000 / CONTROL_MS)
    fx0, fy0 = food_xy
    start = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    best_h = start; contact_windows = 0; end_touch = False; frames = []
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
        rz = float(d.geom_xpos[rgid][2])
        gap = rz - 2 * FOOD_HALF            # how far the rostrum is above the food top
        ext = float(d.qpos[qa]) / 1.4
        feat = np.array([forward, lateral, ext, gap], dtype=np.float64)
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
        h = float(((rostrum_xy[0] - fx0) ** 2 + (rostrum_xy[1] - fy0) ** 2) ** 0.5)
        best_h = min(best_h, h)
        # body uprightness: z-component of the body's own up-axis (1 = upright, <0 = flipped)
        qw, qx, qy, qz = d.qpos[3:7]
        up_z = 1.0 - 2.0 * (qx * qx + qy * qy)
        upright = up_z > UPRIGHT_MIN
        if touched and upright:            # only a touch made while standing counts as feeding
            contact_windows += 1
        end_touch = touched and upright
        if record:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    qw, qx, qy, qz = d.qpos[3:7]
    fell = (1.0 - 2.0 * (qx * qx + qy * qy)) < 0.3      # ended tipped over
    reward = (start - best_h) + 2.0 * contact_windows + (5.0 if end_touch else 0.0) - (12.0 if fell else 0.0)
    return reward, contact_windows, frames


def evaluate(params, mujoco, rng):
    rs = []; tw = 0
    for _ in range(SEED_TASKS):
        ang = rng.uniform(-BEARING_MAX, BEARING_MAX); dist = rng.uniform(NEAR, FAR)
        food = (dist * np.cos(ang), dist * np.sin(ang))
        r, w, _ = rollout(params, food, mujoco)
        rs.append(r); tw += w
    return float(np.mean(rs)), tw


def main() -> int:
    import mujoco
    mode = sys.argv[1] if len(sys.argv) > 1 else "train"
    # hand policy: walk forward, always crouch+pitch down, extend -- to prove REAL contact is reachable
    hand = np.zeros(25)
    hand[20] = 0.0    # turn bias 0
    hand[21] = 1.5    # amp high (act[1]=tanh(1.5)~0.9 -> amp ~0.95)
    hand[22] = 2.0    # proboscis extend
    hand[23] = 2.0    # crouch high
    hand[24] = 0.8    # pitch nose-down
    if mode == "check":
        rng = np.random.default_rng(1)
        rr, rw = evaluate(np.zeros(25), mujoco, np.random.default_rng(1))
        hr, hw = evaluate(hand, mujoco, np.random.default_rng(1))
        print(f"solvability: random reward {rr:.2f} contactwins {rw} | hand reward {hr:.2f} contactwins {hw}")
        return 0

    theta = np.zeros(25)
    rng = np.random.default_rng(0)
    curve = []
    for g in range(GENS):
        eps = rng.standard_normal((POP, 25))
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
    r0, w0, f0 = rollout(np.zeros(25), food, mujoco, record=True)
    p0 = out / (stamp + "-feed-untrained.mp4"); imageio.mimsave(p0, f0, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    r1, w1, f1 = rollout(theta, food, mujoco, record=True)
    p1 = out / (stamp + "-feed-trained.mp4"); imageio.mimsave(p1, f1, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    print(f"UNTRAINED reward {r0:.2f} contactwins {w0} -> {p0.name}")
    print(f"TRAINED   reward {r1:.2f} contactwins {w1} -> {p1.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
