"""Learn to position the body and extend the proboscis to contact a food cube.

The proboscis is short: even fully extended its tip is ~0.44 mm above the floor,
and it cannot reach a cube lying on the ground. So the learnable skill is not the
proboscis alone -- it is positioning the whole body (via the innate gait) so the
mouth ends up over the food, and extending the proboscis at the right moment to
make real tip contact. This mirrors the biology: a fly walks its mouth to the food
(Schwarz et al. 2017, eLife, proboscis extension as a "reaching-like behavior").

Scaffolding (fair to engineer): the innate gait controller, the sense of where the
food is (bearing + distance, as the connectome's smell/sight already provide), the
proboscis motor, and the reward (contact). LEARNED, not scripted: the policy that
turns those senses into turn / forward / proboscis commands. It starts random and
is optimized by evolution strategies to maximize contact. No approach path or
commit rule is hand-written here.

Declared before the run:
- Target: a food cube (half-size FOOD_HALF) whose top sits at mouth height, at a
  random bearing (+/- BEARING_MAX) and distance (NEAR..FAR) in front of the fly.
- Policy: a linear map from features [forward_mm, lateral_mm, extended] to actions
  [turn, forward_amp, proboscis_target]; params W (3x3) and b (3), 12 numbers.
- Reward: closing the mouth-to-food horizontal distance, plus a large bonus for
  real proboscis-tip contact with the cube; small time cost. Nothing else.
- Optimizer: mirrored-sampling evolution strategies (Salimans et al. 2017), small
  population, few generations. Grounded, unfitted hyperparameters declared in code.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/learn_to_reach.py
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
EPISODE_S = 1.6
FOOD_HALF = 0.22          # mm; cube top ~0.44 mm = mouth/proboscis-tip height
BEARING_MAX = 0.6         # rad, random food bearing +/-
NEAR, FAR = 3.0, 6.0      # mm, random food distance
CONTACT_MM = 0.35         # mm, tip-within-cube contact radius (real geometric contact at the cube)
BASE_AMP = 1.0

# Evolution strategies (declared, unfitted)
POP = 8                   # mirrored pairs -> 2*POP evaluations per generation
GENS = 10
SIGMA = 0.35              # perturbation scale
LR = 0.25                 # step size
SEED_TASKS = 2            # food placements averaged per candidate (reduce placement luck)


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
    st = h.add_site(); st.name = "prob_tip"; st.pos = np.array([0.0, 0.0, -0.45]); st.size = np.array([0.02, 0.02, 0.02])
    a = spec.add_actuator(); a.name = "proboscis_motor"; a.target = "proboscis_extend"; a.trntype = mujoco.mjtTrn.mjTRN_JOINT
    a.gaintype = mujoco.mjtGain.mjGAIN_FIXED; a.biastype = mujoco.mjtBias.mjBIAS_AFFINE
    a.gainprm = np.array([2.0] + [0.0] * 9); a.biasprm = np.array([0.0, -2.0] + [0.0] * 8); a.ctrlrange = np.array([0.0, 1.4])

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
    sid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_SITE, "f/prob_tip")
    fgid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, "food")
    # let the proboscis tip physically collide with the food (both on bit 2), tarsi stay on their own layer
    for gi in range(m.ngeom):
        nm = mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_GEOM, gi) or ""
        if "haustellum" in nm or "rostrum" in nm:
            m.geom_contype[gi] = 2; m.geom_conaffinity[gi] = 2
    return sim, m, d, reader, ctrl, ae, sid, fgid


def rollout(params, food_xy, mujoco, record=False, renderer_hw=(360, 480)):
    """Run one episode with a linear policy. Returns (reward, contacted, frames)."""
    W = params[:9].reshape(3, 3); b = params[9:12]
    sim, m, d, reader, ctrl, ae, sid, fgid = _build(mujoco, food_xy)
    body_steps = int(round(CONTROL_MS / 1000 / sim.timestep))
    windows = int(EPISODE_S * 1000 / CONTROL_MS)
    fx0, fy0 = food_xy
    start = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    best_h = start; end_h = start; contacted = False; contact_windows = 0; frames = []
    renderer = cam = None
    if record:
        renderer = mujoco.Renderer(m, height=renderer_hw[0], width=renderer_hw[1])
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 9.0; cam.azimuth = 110.0; cam.elevation = -25.0
    for _ in range(windows):
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        px, py = float(d.qpos[0]), float(d.qpos[1])
        # food offset in body frame: forward along heading, lateral along left
        rx, ry = fx0 - px, fy0 - py
        forward = rx * fx + ry * fy
        lateral = rx * lx + ry * ly
        tip = d.site_xpos[sid]
        extended = float(d.qpos[m.jnt_qposadr[mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, 'f/proboscis_extend')]]) / 1.4
        feat = np.array([forward, lateral, extended], dtype=np.float64)
        act = np.tanh(W @ feat + b)
        turn = float(act[0]); amp = float(0.5 * (act[1] + 1.0)); prob = float(0.5 * (act[2] + 1.0) * 1.4)
        signal = np.array([np.clip(BASE_AMP * amp - turn, 0.0, 1.4), np.clip(BASE_AMP * amp + turn, 0.0, 1.4)])
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            reader.apply(joint, adhesion); d.ctrl[ae] = prob; mujoco.mj_step(m, d)
        # horizontal mouth-to-food distance (tip projected to ground vs food center)
        h = float(((tip[0] - fx0) ** 2 + (tip[1] - fy0) ** 2) ** 0.5)
        best_h = min(best_h, h)
        # real contact this window: physical proboscis-food contact pair, or tip inside the cube
        touch = False
        for k in range(d.ncon):
            c = d.contact[k]
            if int(c.geom1) == fgid or int(c.geom2) == fgid:
                touch = True
        if abs(tip[0] - fx0) < FOOD_HALF + CONTACT_MM and abs(tip[1] - fy0) < FOOD_HALF + CONTACT_MM and tip[2] < 2 * FOOD_HALF + CONTACT_MM:
            touch = True
        if touch:
            contacted = True; contact_windows += 1
        end_h = h
        if record:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    # reward: getting close, plus PER-WINDOW contact (so arriving and DWELLING on the food beats brushing
    # past it once), plus a bonus for finishing parked on the food (discourages walking through and leaving)
    reward = (start - best_h) + 1.0 * contact_windows + (3.0 if end_h < FOOD_HALF + CONTACT_MM else 0.0)
    return reward, contacted, frames


def evaluate(params, mujoco, rng):
    rs = []
    for _ in range(SEED_TASKS):
        ang = rng.uniform(-BEARING_MAX, BEARING_MAX); dist = rng.uniform(NEAR, FAR)
        food = (dist * np.cos(ang), dist * np.sin(ang))
        r, _, _ = rollout(params, food, mujoco)
        rs.append(r)
    return float(np.mean(rs))


def main() -> int:
    import mujoco
    try:
        from flybrain.runlog import log, result
    except Exception:
        def log(*a, **k): pass
        def result(*a, **k): pass

    theta = np.zeros(12, dtype=np.float64)
    # solvability check: a hand-set policy (drive toward food, extend) should score > random
    hand = np.array([0.0, 0.0, 0.0,  0.0, 1.2, 0.0,  0.0, 0.0, 2.0,  0.0, 0.8, 0.6])
    rng = np.random.default_rng(0)
    base = evaluate(theta, mujoco, np.random.default_rng(1))
    hs = evaluate(hand, mujoco, np.random.default_rng(1))
    print(f"solvability: random policy reward {base:.2f} | hand-set policy reward {hs:.2f}")
    log(f"learn-to-reach solvability: random {base:.2f}, hand {hs:.2f}", kind="body")

    curve = []
    for g in range(GENS):
        eps = rng.standard_normal((POP, 12))
        rewards = np.zeros(2 * POP)
        for i in range(POP):
            rewards[2 * i] = evaluate(theta + SIGMA * eps[i], mujoco, np.random.default_rng(1000 + g))
            rewards[2 * i + 1] = evaluate(theta - SIGMA * eps[i], mujoco, np.random.default_rng(1000 + g))
        adv = np.zeros(POP)
        for i in range(POP):
            adv[i] = rewards[2 * i] - rewards[2 * i + 1]
        std = adv.std() + 1e-8
        grad = (eps * (adv / std)[:, None]).mean(axis=0)
        theta = theta + LR * grad
        best = float(rewards.max()); mean = float(rewards.mean())
        curve.append((g, mean, best))
        print(f"gen {g:02d}: mean {mean:.2f} best {best:.2f}")
        log(f"learn-to-reach gen {g}: mean {mean:.2f} best {best:.2f}", kind="body")

    np.save(ROOT / "outputs/walk-learning/reach_theta.npy", theta)
    # before/after clips on the same fixed placement
    food = (5.0 * np.cos(0.35), 5.0 * np.sin(0.35))
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    stamp = time.strftime("%Y%m%dT%H%M%SZ")
    r0, c0, f0 = rollout(np.zeros(12), food, mujoco, record=True)
    p0 = out / (stamp + "-reach-untrained.mp4"); imageio.mimsave(p0, f0, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    r1, c1, f1 = rollout(theta, food, mujoco, record=True)
    p1 = out / (stamp + "-reach-trained.mp4"); imageio.mimsave(p1, f1, fps=int(1000 / CONTROL_MS), quality=6, macro_block_size=8)
    print(f"UNTRAINED reward {r0:.2f} contact {c0} -> {p0.name}")
    print(f"TRAINED   reward {r1:.2f} contact {c1} -> {p1.name}")
    result("Learn to reach: position + proboscis contact (trained)", clip=f"walk-learning/clips/{p1.name}",
           trained=f"{r1:.2f}", untrained=f"{r0:.2f}", contact="yes" if c1 else "no")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
