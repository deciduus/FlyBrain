"""Actor-critic (PPO) learner for the maze feeding puzzle.

The evolution search cannot learn the detour (docs/findings/2026-09-15-maze-needs-
actor-critic.md): it collapses each episode to one scalar and is sample-starved for a
nonlinear policy. This is the roadmap's learner upgrade (item B): a per-step actor-
critic that uses the dense per-step ENERGY reward and a value function to assign
credit at each 20 ms control step. Pure numpy, zero new dependencies.

Reuses the maze simulation from scripts/maze_feed.py (barrier + wall-feelers + gait +
rostrum-lift reach + feeding-arrest/soft-grip stop + energy budget). The per-step
reward is the net energy change that window (intake minus metabolic + movement cost),
plus a small progress-shaping term. Actions [turn, amp, proboscis] are a diagonal
Gaussian (mean from the actor MLP, one learnable log-std per action), squashed to
their control ranges.

Run:  .runtime/flygym/Scripts/python.exe scripts/ppo_feed.py
"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import scripts.maze_feed as MZ

H = 32                      # hidden units
NFEAT = MZ.NFEAT
NACT = MZ.NACT
GAMMA = 0.99
LAM = 0.95
CLIP = 0.2
VCOEF = 0.5
ENTCOEF = 0.01
LR = 6e-3
EPOCHS = 6
MINIBATCH = 256
ITERS = 70
ROLLOUTS_PER_ITER = 6      # episodes collected per update
PROGRESS_SHAPE = 0.15      # small dense shaping on closing distance
REWARD_SCALE = 12.0        # per-step energy deltas are ~0.01; scale so advantages/gradients are usable


def _init(rng):
    def he(o, i): return rng.standard_normal((o, i)) * np.sqrt(2.0 / i)
    return {
        "W1": he(H, NFEAT), "b1": np.zeros(H),
        "Wmu": he(NACT, H) * 0.1, "bmu": np.zeros(NACT), "logstd": np.full(NACT, -0.5),
        "C1": he(H, NFEAT), "cb1": np.zeros(H), "Cv": he(1, H) * 0.1, "cvb": np.zeros(1),
    }


def _actor(p, feat):        # feat (B,NFEAT) -> mean (B,NACT), hidden
    h = np.tanh(feat @ p["W1"].T + p["b1"])
    mu = h @ p["Wmu"].T + p["bmu"]
    return mu, h


def _critic(p, feat):
    hc = np.tanh(feat @ p["C1"].T + p["cb1"])
    v = (hc @ p["Cv"].T + p["cvb"])[:, 0]
    return v, hc


def _logprob(mu, logstd, a):
    std = np.exp(logstd)
    return (-0.5 * ((a - mu) / std) ** 2 - logstd - 0.5 * np.log(2 * np.pi)).sum(axis=1)


def _controls(a):           # squash raw gaussian sample to control ranges
    t = np.tanh(a)
    turn = float(t[0]); amp = float(0.5 * (t[1] + 1.0)); prob = float(0.5 * (t[2] + 1.0))
    return turn, amp, prob


def _food_curric(rng, wall_half_y):
    # food behind the wall within its shadow, so a straight line is always blocked;
    # at a short wall the detour is small, growing as the wall grows (curriculum)
    fx = rng.uniform(MZ.WALL_X + 0.9, MZ.WALL_X + 2.0)
    fy = rng.uniform(-0.6 * wall_half_y, 0.6 * wall_half_y)
    return (fx, fy)


def collect(p, food, mujoco, rng, record=False, wall_half_y=MZ.WALL_HALF_Y):
    """One episode; returns per-step (feat, action, logprob, reward, value) + frames."""
    sim, m, d, reader, ctrl, ar, ae, fgid, rgid, head = MZ._build(mujoco, food, wall_half_y=wall_half_y)
    body_steps = int(round(MZ.CONTROL_MS / 1000 / sim.timestep))
    windows = int(MZ.EPISODE_S * 1000 / MZ.CONTROL_MS)
    fx0, fy0 = food
    jid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_JOINT, "f/proboscis_extend"); qa = m.jnt_qposadr[jid]
    E = MZ.E0; crop = 0.0; arrest = 1.0; prev_touched = False
    feats = []; acts = []; lps = []; rews = []; vals = []; frames = []
    renderer = cam = None
    if record:
        renderer = mujoco.Renderer(m, height=360, width=520)
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 12.0; cam.azimuth = 90.0; cam.elevation = -55.0
    prev_dist = float((fx0 ** 2 + fy0 ** 2) ** 0.5)
    for _ in range(windows):
        (fx, fy), (lx, ly) = MZ._heading(d.qpos[3:7])
        px, py = float(d.qpos[0]), float(d.qpos[1])
        rx, ry = fx0 - px, fy0 - py
        forward = rx * fx + ry * fy; lateral = rx * lx + ry * ly
        rz = float(d.geom_xpos[rgid][2]); gap = rz - 2 * MZ.FOOD_HALF
        ext = float(d.qpos[qa]) / 1.4
        qw, qx, qy, qz = d.qpos[3:7]; up_z = 1.0 - 2.0 * (qx * qx + qy * qy)
        hunger = (MZ.SETPOINT - E) / MZ.E0; crop_fill = crop / MZ.CROP_CAP
        wl, wc, wr = MZ._whiskers(mujoco, m, d, head, (fx, fy), (lx, ly))
        # normalize features to ~unit scale (distances are in mm ~[-6,6]; the rest already ~[0,1])
        feat = np.array([forward / 5.0, lateral / 5.0, ext, gap / 0.6, hunger, crop_fill, up_z,
                         wl / MZ.WHISK_MAX, wc / MZ.WHISK_MAX, wr / MZ.WHISK_MAX], dtype=np.float64)
        mu, _ = _actor(p, feat[None, :]); mu = mu[0]
        std = np.exp(p["logstd"])
        a = mu + std * rng.standard_normal(NACT)
        lp = float(_logprob(mu[None, :], p["logstd"], a[None, :])[0])
        v = float(_critic(p, feat[None, :])[0][0])
        turn, amp, prob = _controls(a)
        arrest = arrest * 0.6 if prev_touched else min(1.0, arrest + 0.15)
        signal = np.array([np.clip((MZ.BASE_AMP * amp - turn) * arrest, 0.0, 1.4),
                           np.clip((MZ.BASE_AMP * amp + turn) * arrest, 0.0, 1.4)])
        touched = False; drive_mag = 0.5 * (signal[0] + signal[1])
        for _ in range(body_steps):
            joint, adhesion = ctrl.step(signal, *reader.read())
            if drive_mag < MZ.STANCE_DEADBAND:
                adhesion = MZ._ALL_GRIP
            reader.apply(joint, adhesion)
            d.ctrl[ae] = prob * 1.4; d.ctrl[ar] = prob * MZ.LIFT_RANGE
            mujoco.mj_step(m, d)
            for kk in range(d.ncon):
                c = d.contact[kk]
                if int(c.geom1) == fgid or int(c.geom2) == fgid:
                    touched = True
        effort = amp + abs(turn) + 0.3 * prob
        cost = (MZ.BASAL_COST + MZ.MOVE_COST * effort) * MZ.DT
        intake = 0.0
        if touched and up_z > MZ.UPRIGHT_MIN and crop < MZ.CROP_CAP:
            intake = MZ.INTAKE_RATE * (1.0 - crop / MZ.CROP_CAP) * MZ.DT; crop += intake
        crop = max(0.0, crop - MZ.DIGEST_RATE * MZ.DT); E = E - cost + intake
        prev_touched = touched
        hxy = d.geom_xpos[rgid][:2]
        dist = float(((hxy[0] - fx0) ** 2 + (hxy[1] - fy0) ** 2) ** 0.5)
        reward = REWARD_SCALE * ((intake - cost) + PROGRESS_SHAPE * (prev_dist - dist)); prev_dist = dist
        feats.append(feat); acts.append(a); lps.append(lp); rews.append(reward); vals.append(v)
        if record:
            cam.lookat[:] = (0.5 * (px + fx0), 0.5 * (py + fy0), 0.0)
            renderer.update_scene(d, cam); frames.append(renderer.render().copy())
    if renderer is not None:
        renderer.close()
    return (np.array(feats), np.array(acts), np.array(lps), np.array(rews), np.array(vals),
            {"E": E, "crop": crop}, frames)


def _gae(rews, vals):
    T = len(rews); adv = np.zeros(T); last = 0.0
    for t in range(T - 1, -1, -1):
        nextv = vals[t + 1] if t + 1 < T else 0.0
        delta = rews[t] + GAMMA * nextv - vals[t]
        adv[t] = last = delta + GAMMA * LAM * last
    return adv, adv + vals


def _adam_step(p, g, st, lr, t):
    for k in g:
        st["m"][k] = 0.9 * st["m"][k] + 0.1 * g[k]
        st["v"][k] = 0.999 * st["v"][k] + 0.001 * (g[k] ** 2)
        mhat = st["m"][k] / (1 - 0.9 ** t); vhat = st["v"][k] / (1 - 0.999 ** t)
        p[k] -= lr * mhat / (np.sqrt(vhat) + 1e-8)


def update(p, F, A, LP, ADV, RET, st, t0):
    ADV = (ADV - ADV.mean()) / (ADV.std() + 1e-8)
    n = len(F); idx = np.arange(n)
    for _ in range(EPOCHS):
        np.random.shuffle(idx)
        for s in range(0, n, MINIBATCH):
            mb = idx[s:s + MINIBATCH]
            f, a, lp_old, adv, ret = F[mb], A[mb], LP[mb], ADV[mb], RET[mb]
            # --- forward ---
            h = np.tanh(f @ p["W1"].T + p["b1"]); mu = h @ p["Wmu"].T + p["bmu"]
            std = np.exp(p["logstd"]); logstd = p["logstd"]
            lp_new = (-0.5 * ((a - mu) / std) ** 2 - logstd - 0.5 * np.log(2 * np.pi)).sum(1)
            ratio = np.exp(np.clip(lp_new - lp_old, -20, 20))
            hc = np.tanh(f @ p["C1"].T + p["cb1"]); v = hc @ p["Cv"].T + p["cvb"]
            # --- policy grad (clipped surrogate) ---
            unclipped = ratio * adv; clipped = np.clip(ratio, 1 - CLIP, 1 + CLIP) * adv
            use = (unclipped <= clipped).astype(np.float64)          # 1 where unclipped active
            dL_dratio = -(use * adv) / len(mb)
            dratio = dL_dratio * ratio                              # d/d logprob
            # entropy bonus: H = sum(logstd + const); dH/dlogstd = 1
            dmu = dratio[:, None] * (a - mu) / std ** 2
            dlogstd = (dratio[:, None] * (((a - mu) ** 2) / std ** 2 - 1.0)).sum(0) - ENTCOEF * np.ones(NACT)
            g = {k: np.zeros_like(p[k]) for k in p}
            g["bmu"] = dmu.sum(0); g["Wmu"] = dmu.T @ h
            dh = dmu @ p["Wmu"] * (1 - h ** 2)
            g["b1"] = dh.sum(0); g["W1"] = dh.T @ f
            g["logstd"] = dlogstd
            # --- value grad ---
            dv = VCOEF * 2.0 * (v[:, 0] - ret)[:, None] / len(mb)
            g["cvb"] = dv.sum(0); g["Cv"] = dv.T @ hc
            dhc = dv @ p["Cv"] * (1 - hc ** 2)
            g["cb1"] = dhc.sum(0); g["C1"] = dhc.T @ f
            t0[0] += 1
            _adam_step(p, g, st, LR, t0[0])
    return p


def main() -> int:
    import mujoco
    rng = np.random.default_rng(0)
    p = _init(rng)
    st = {"m": {k: np.zeros_like(p[k]) for k in p}, "v": {k: np.zeros_like(p[k]) for k in p}}
    t0 = [0]
    WALL_MIN, WALL_MAX = 0.3, MZ.WALL_HALF_Y      # curriculum: short wall -> full wall
    level = 0.0
    for it in range(ITERS):
        wall_half_y = WALL_MIN + level * (WALL_MAX - WALL_MIN)
        F = []; A = []; LP = []; ADV = []; RET = []; ate_tot = 0.0; er = 0.0; fed = 0
        for _ in range(ROLLOUTS_PER_ITER):
            food = _food_curric(rng, wall_half_y)
            f, a, lp, rw, vl, info, _ = collect(p, food, mujoco, rng, wall_half_y=wall_half_y)
            adv, ret = _gae(rw, vl)
            F.append(f); A.append(a); LP.append(lp); ADV.append(adv); RET.append(ret)
            er += rw.sum(); net = info["E"] - MZ.E0; ate_tot += net
            if net > 1.0:
                fed += 1
        F = np.concatenate(F); A = np.concatenate(A); LP = np.concatenate(LP)
        ADV = np.concatenate(ADV); RET = np.concatenate(RET)
        update(p, F, A, LP, ADV, RET, st, t0)
        success = fed / ROLLOUTS_PER_ITER
        if success >= 0.5 and level < 1.0:        # advance difficulty when it is reliably feeding
            level = min(1.0, level + 0.1)
        print(f"iter {it:02d}: wall {wall_half_y:.2f} level {level:.1f} fed {fed}/{ROLLOUTS_PER_ITER} mean net-energy {ate_tot / ROLLOUTS_PER_ITER:.2f} logstd {np.round(p['logstd'],2)}")
    np.save(ROOT / "outputs/walk-learning/ppo_maze.npy", np.concatenate([p[k].ravel() for k in sorted(p)]))
    # demo clip on a fixed placement (greedy: mean action)
    food = (4.6, 0.4)
    fx0, fy0 = food
    _, _, _, rw, _, info, frames = collect(p, food, mujoco, np.random.default_rng(123), record=True, wall_half_y=MZ.WALL_HALF_Y)
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    import imageio.v2 as imageio
    stamp = time.strftime("%Y%m%dT%H%M%SZ")
    path = out / (stamp + "-ppo-maze.mp4"); imageio.mimsave(path, frames, fps=int(1000 / MZ.CONTROL_MS), quality=6, macro_block_size=8)
    print(f"PPO maze demo: net-energy {info['E'] - MZ.E0:.2f} -> {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
