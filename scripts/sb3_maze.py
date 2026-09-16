"""Vetted-learner (stable-baselines3 PPO) on the feeding / maze task.

The hand-rolled numpy PPO had provably-correct gradients but plateaued (~3/8 feeding)
and tuning did not close it (docs/findings/2026-09-15-maze-needs-actor-critic.md). This
wraps the SAME simulation (maze_feed: gait + rostrum-lift reach + feeding-arrest/soft-
grip stop + energy budget + wall feelers) as a Gymnasium env and trains SB3 PPO -- a
battle-tested implementation -- so the learner is trustworthy.

Gate first: `python scripts/sb3_maze.py gate` trains on the NO-WALL feeding case; the
vetted learner must reach a full crop (matching the evolution-strategies result) before
the maze. `python scripts/sb3_maze.py maze` runs the curriculum (short wall -> full).

Runs in the flygym venv (now has torch + stable-baselines3):
    .runtime/flygym/Scripts/python.exe scripts/sb3_maze.py gate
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

import gymnasium as gym
from gymnasium import spaces

import scripts.maze_feed as MZ

REWARD_SCALE = 12.0
PROGRESS_SHAPE = 0.15
N_ENVS = 6                  # parallel simulators (honest speedup: collect from many flies across cores)


import json as _json


def _ensure_viewer():
    """Auto-launch the live viewer (plays the current policy continuously to the hero)."""
    import subprocess
    try:
        v = ROOT / "scripts" / "live_viewer.py"
        if v.exists():
            subprocess.Popen([sys.executable, str(v)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, cwd=str(ROOT))
            print("[viewer] launched (live policy view)", flush=True)
    except Exception as e:
        print(f"[viewer] could not auto-launch ({e})", flush=True)


def _live_callback():
    from stable_baselines3.common.callbacks import BaseCallback

    class _LiveSave(BaseCallback):
        def __init__(self):
            super().__init__(); self.wall = 0.05
        def _on_step(self):
            return True
        def _on_rollout_end(self):
            try:                                    # save latest policy + status for the viewer, every rollout
                self.model.save(str(ROOT / "outputs/walk-learning/live_latest"))
                (ROOT / "outputs/walk-learning/live_status.json").write_text(
                    _json.dumps({"wall": self.wall, "timesteps": int(self.num_timesteps)}), encoding="utf-8")
            except Exception:
                pass
    return _LiveSave()


def _ensure_dashboard(port=8770):
    """Auto-launch the live dashboard if it is not already up -- the run brings its own view."""
    import socket, subprocess
    try:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                print(f"[dashboard] already live -> http://localhost:{port}", flush=True); return
        dash = ROOT / "scripts" / "live_dashboard.py"
        if dash.exists():
            subprocess.Popen([sys.executable, str(dash)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             cwd=str(ROOT))
            print(f"[dashboard] launched -> http://localhost:{port}", flush=True)
    except Exception as e:
        print(f"[dashboard] could not auto-launch ({e})", flush=True)


def _make_env(wall_half_y, food_mode):
    def _f():
        return FeedingMazeEnv(wall_half_y=wall_half_y, food_mode=food_mode)
    return _f


def _venv(wall_half_y, food_mode):
    from stable_baselines3.common.vec_env import SubprocVecEnv
    return SubprocVecEnv([_make_env(wall_half_y, food_mode) for _ in range(N_ENVS)])


class FeedingMazeEnv(gym.Env):
    """One control window per step. Wraps the maze_feed simulation + energy budget."""

    metadata = {"render_modes": []}

    def __init__(self, wall_half_y=0.05, food_mode="ahead", record=False):
        super().__init__()
        import mujoco
        self.mj = mujoco
        self.wall_half_y = wall_half_y
        self.food_mode = food_mode          # "ahead" (gate) or "behind" (maze)
        self.record = record
        self.observation_space = spaces.Box(-np.inf, np.inf, shape=(MZ.NFEAT,), dtype=np.float32)
        self.action_space = spaces.Box(-1.0, 1.0, shape=(MZ.NACT,), dtype=np.float32)
        self._windows = int(MZ.EPISODE_S * 1000 / MZ.CONTROL_MS)
        self.frames = []

    def _food(self):
        if self.food_mode == "behind":
            fx = self._rng.uniform(MZ.WALL_X + 0.9, MZ.WALL_X + 2.0)
            fy = self._rng.uniform(-0.6 * self.wall_half_y, 0.6 * self.wall_half_y)
        else:
            fx = self._rng.uniform(3.5, 4.5); fy = self._rng.uniform(-0.3, 0.3)
        return (fx, fy)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self._rng = np.random.default_rng(seed if seed is not None else np.random.randint(1 << 30))
        self.food = self._food()
        (self.sim, self.m, self.d, self.reader, self.ctrl, self.ar, self.ae,
         self.fgid, self.rgid, self.head) = MZ._build(self.mj, self.food, wall_half_y=self.wall_half_y)
        self.body_steps = int(round(MZ.CONTROL_MS / 1000 / self.sim.timestep))
        self._jqa = self.m.jnt_qposadr[self.mj.mj_name2id(self.m, self.mj.mjtObj.mjOBJ_JOINT, "f/proboscis_extend")]
        self.wgid = self.mj.mj_name2id(self.m, self.mj.mjtObj.mjOBJ_GEOM, "barrier")   # for the wall-bump penalty
        self.E = MZ.E0; self.crop = 0.0; self.arrest = 1.0; self.prev_touched = False; self.t = 0
        self.prev_dist = float((self.food[0] ** 2 + self.food[1] ** 2) ** 0.5); self.ate = 0.0
        self._wall_bump = 0.0        # mechanosensory contact-with-surface sense (feel, not a penalty)
        self.frames = []
        return self._obs(), {}

    def _obs(self):
        d = self.d; (fx, fy), (lx, ly) = MZ._heading(d.qpos[3:7])
        px, py = float(d.qpos[0]), float(d.qpos[1])
        rx, ry = self.food[0] - px, self.food[1] - py
        forward = rx * fx + ry * fy; lateral = rx * lx + ry * ly
        rz = float(d.geom_xpos[self.rgid][2]); gap = rz - 2 * MZ.FOOD_HALF
        ext = float(d.qpos[self._jqa]) / 1.4
        qw, qx, qy, qz = d.qpos[3:7]; up_z = 1.0 - 2.0 * (qx * qx + qy * qy)
        hunger = (MZ.SETPOINT - self.E) / MZ.E0; crop_fill = self.crop / MZ.CROP_CAP
        wl, wc, wr = MZ._whiskers(self.mj, self.m, d, self.head, (fx, fy), (lx, ly))
        self._heading_cache = (fx, fy, lx, ly, px, py)
        return np.array([forward / 5.0, lateral / 5.0, ext, gap / 0.6, hunger, crop_fill, up_z,
                         wl / MZ.WHISK_MAX, wc / MZ.WHISK_MAX, wr / MZ.WHISK_MAX, self._wall_bump], dtype=np.float32)

    def step(self, action):
        mj = self.mj; d = self.d
        turn = float(action[0]); amp = float(0.5 * (action[1] + 1.0)); prob = float(0.5 * (action[2] + 1.0))
        self.arrest = self.arrest * 0.6 if self.prev_touched else min(1.0, self.arrest + 0.15)
        signal = np.array([np.clip((MZ.BASE_AMP * amp - turn) * self.arrest, 0.0, 1.4),
                           np.clip((MZ.BASE_AMP * amp + turn) * self.arrest, 0.0, 1.4)])
        drive_mag = 0.5 * (signal[0] + signal[1]); touched = False; wall_hit = False
        for _ in range(self.body_steps):
            joint, adhesion = self.ctrl.step(signal, *self.reader.read())
            if drive_mag < MZ.STANCE_DEADBAND:
                adhesion = MZ._ALL_GRIP
            self.reader.apply(joint, adhesion)
            d.ctrl[self.ae] = prob * 1.4; d.ctrl[self.ar] = prob * MZ.LIFT_RANGE
            mj.mj_step(self.m, d)
            for kk in range(d.ncon):
                c = d.contact[kk]
                if int(c.geom1) == self.fgid or int(c.geom2) == self.fgid:
                    touched = True
                if self.wgid >= 0 and (int(c.geom1) == self.wgid or int(c.geom2) == self.wgid):
                    wall_hit = True                 # the fly bumped the barrier -> it should learn to avoid this
        effort = amp + abs(turn) + 0.3 * prob
        cost = (MZ.BASAL_COST + MZ.MOVE_COST * effort) * MZ.DT
        qw, qx, qy, qz = d.qpos[3:7]; up_z = 1.0 - 2.0 * (qx * qx + qy * qy)
        intake = 0.0
        if touched and up_z > MZ.UPRIGHT_MIN and self.crop < MZ.CROP_CAP:
            intake = MZ.INTAKE_RATE * (1.0 - self.crop / MZ.CROP_CAP) * MZ.DT; self.crop += intake; self.ate += intake
        self.crop = max(0.0, self.crop - MZ.DIGEST_RATE * MZ.DT); self.E = self.E - cost + intake
        self.prev_touched = touched
        self._wall_bump = 1.0 if wall_hit else 0.0    # the fly feels the surface; consequence is via energy, not a penalty
        hxy = d.geom_xpos[self.rgid][:2]
        dist = float(((hxy[0] - self.food[0]) ** 2 + (hxy[1] - self.food[1]) ** 2) ** 0.5)
        reward = REWARD_SCALE * ((intake - cost) + PROGRESS_SHAPE * (self.prev_dist - dist)); self.prev_dist = dist
        self.t += 1
        terminated = False; truncated = self.t >= self._windows
        obs = self._obs()
        if self.record:
            self._render()
        return obs, float(reward), terminated, truncated, {"ate": self.ate, "E": self.E}

    def _render(self):
        if not hasattr(self, "_renderer"):
            self._renderer = self.mj.Renderer(self.m, height=360, width=520)
            self._cam = self.mj.MjvCamera(); self.mj.mjv_defaultCamera(self._cam)
            self._cam.type = self.mj.mjtCamera.mjCAMERA_FREE
            self._cam.distance = 12.0; self._cam.azimuth = 90.0; self._cam.elevation = -55.0
            self._opt = self.mj.MjvOption()
            for g in range(6):
                self._opt.geomgroup[g] = 1        # draw ALL groups, incl. the wall (group 4)
        fx, fy, lx, ly, px, py = self._heading_cache
        self._cam.lookat[:] = (0.5 * (px + self.food[0]), 0.5 * (py + self.food[1]), 0.0)
        self._renderer.update_scene(self.d, self._cam, self._opt); self.frames.append(self._renderer.render().copy())


try:
    from flybrain.runlog import log as _rlog, result as _rresult
except Exception:
    def _rlog(*a, **k): pass
    def _rresult(*a, **k): pass


def _snapshot(model, wall_half_y, food_mode, tag, fed, net):
    """Render a short clip of the CURRENT policy and push it + metrics to the live dashboard."""
    try:
        import imageio.v2 as imageio
        env = FeedingMazeEnv(wall_half_y=wall_half_y, food_mode=food_mode, record=True)
        obs, _ = env.reset(seed=99); done = False; steps = 0
        while not done and steps < 90:      # ~1.8 s snapshot
            act, _ = model.predict(obs, deterministic=True)
            obs, r, term, trunc, info = env.step(act); done = term or trunc; steps += 1
        out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
        path = out / (time.strftime("%Y%m%dT%H%M%SZ") + f"-live-{tag}.mp4")
        if env.frames:
            imageio.mimsave(path, env.frames, fps=int(1000 / MZ.CONTROL_MS), quality=5, macro_block_size=8)
            _rresult(f"live: {tag} wall {wall_half_y:.1f}", clip=f"walk-learning/clips/{path.name}",
                     fed=f"{fed}/8", net=f"{net:.1f}")
    except Exception:
        pass


def _eval(model, wall_half_y, food_mode, n=8):
    fed = 0; nets = []
    for i in range(n):
        env = FeedingMazeEnv(wall_half_y=wall_half_y, food_mode=food_mode)
        obs, _ = env.reset(seed=1000 + i); done = False
        while not done:
            act, _ = model.predict(obs, deterministic=True)
            obs, r, term, trunc, info = env.step(act); done = term or trunc
        net = info["E"] - MZ.E0; nets.append(net); fed += (net > 1.0)
    return fed, float(np.mean(nets))


def main() -> int:
    from stable_baselines3 import PPO
    mode = sys.argv[1] if len(sys.argv) > 1 else "gate"
    _ensure_dashboard()      # the run brings its own live view up -> http://localhost:8770
    _ensure_viewer()         # continuously plays the current policy to the dashboard hero
    cb = _live_callback()
    if mode == "gate":
        env = _venv(0.05, "ahead")
        model = PPO("MlpPolicy", env, n_steps=512, batch_size=256, gae_lambda=0.95, gamma=0.99,
                    ent_coef=0.01, learning_rate=3e-4, n_epochs=10, verbose=0,
                    policy_kwargs=dict(net_arch=[64, 64]), seed=0)
        for done_steps in range(0, 200_000, 25_000):
            model.learn(25_000, reset_num_timesteps=(done_steps == 0), progress_bar=False, callback=cb)
            fed, net = _eval(model, 0.05, "ahead", n=8)
            print(f"[gate] steps {done_steps + 25_000:>7} : fed {fed}/8  mean net-energy {net:.2f}", flush=True)
            _rlog(f"gate {done_steps + 25_000} steps: fed {fed}/8 net {net:.2f}", kind="train")
            _snapshot(model, 0.05, "ahead", "gate", fed, net)
        model.save(str(ROOT / "outputs/walk-learning/sb3_gate"))
        wall, food_mode = 0.05, "ahead"
    else:
        # incremental curriculum: grow the wall as the fly reliably feeds behind it
        levels = [0.3, 0.5, 0.7, 0.9, 1.1, 1.3, MZ.WALL_HALF_Y]
        prog = ROOT / "outputs/walk-learning/maze_progress.jsonl"   # persistent history for visibility + resume
        # RESUME: pick up after the highest wall already mastered (checkpoints persist across restarts)
        model = None; resume_ck = None; start_idx = 0
        for i, lvl in enumerate(levels):
            ck = ROOT / f"outputs/walk-learning/sb3_maze_w{int(round(lvl*10)):02d}.zip"
            if ck.exists():
                resume_ck = ck; start_idx = i + 1
        if resume_ck is not None:
            nxt = levels[start_idx] if start_idx < len(levels) else levels[-1]
            print(f"[maze] RESUMING: mastered up to wall {levels[start_idx-1]:.1f}, continuing from {nxt:.1f}", flush=True)
            _rlog(f"resume: mastered up to wall {levels[start_idx-1]:.1f}", kind="train")
        for idx in range(start_idx, len(levels)):
            lvl = levels[idx]; cb.wall = lvl
            env = _venv(lvl, "behind")
            if model is None:
                if resume_ck is not None:
                    model = PPO.load(str(resume_ck), env=env); print(f"[maze] loaded {resume_ck.name}", flush=True)
                else:
                    model = PPO("MlpPolicy", env, n_steps=512, batch_size=256, gae_lambda=0.95, gamma=0.99,
                                ent_coef=0.01, learning_rate=3e-4, n_epochs=10, verbose=0,
                                policy_kwargs=dict(net_arch=[64, 64]), seed=0)
            else:
                model.set_env(env)
            advanced = False
            for chunk in range(6):                       # up to 6 x 25k per level
                model.learn(25_000, reset_num_timesteps=False, progress_bar=False, callback=cb)
                fed, net = _eval(model, lvl, "behind", n=8)
                print(f"[maze] wall {lvl:.1f} chunk {chunk} : fed {fed}/8  mean net-energy {net:.2f}", flush=True)
                _rlog(f"maze wall {lvl:.1f} chunk {chunk}: fed {fed}/8 net {net:.2f}", kind="train")
                try:                                     # persistent progress history (visibility + audit)
                    with open(prog, "a", encoding="utf-8") as fh:
                        fh.write(_json.dumps({"ts": time.time(), "wall": lvl, "chunk": chunk, "fed": fed, "net": round(net, 2)}) + "\n")
                except Exception:
                    pass
                _snapshot(model, lvl, "behind", f"maze-w{lvl:.1f}", fed, net)
                model.save(str(ROOT / "outputs/walk-learning/live_latest"))   # always keep the latest (resumable)
                if fed >= 6:                             # mastered this wall -> SAVE checkpoint, then grow
                    ckpt = ROOT / f"outputs/walk-learning/sb3_maze_w{int(round(lvl*10)):02d}"
                    model.save(str(ckpt))
                    print(f"[maze] saved checkpoint {ckpt.name} (fed {fed}/8)", flush=True)
                    _rlog(f"checkpoint saved: wall {lvl:.1f} mastered ({fed}/8)", kind="train")
                    advanced = True; break
            if not advanced:
                print(f"[maze] stalled at wall {lvl:.1f} (fed {fed}/8) -- not advancing", flush=True)
                break
        if model is not None:
            model.save(str(ROOT / "outputs/walk-learning/sb3_maze"))
        wall, food_mode = MZ.WALL_HALF_Y, "behind"
    # demo clip at the hardest level reached
    env = FeedingMazeEnv(wall_half_y=wall, food_mode=food_mode, record=True)
    obs, _ = env.reset(seed=7); done = False
    while not done:
        act, _ = model.predict(obs, deterministic=True); obs, r, term, trunc, info = env.step(act); done = term or trunc
    import imageio.v2 as imageio
    out = ROOT / "outputs/walk-learning/clips"; out.mkdir(parents=True, exist_ok=True)
    path = out / (time.strftime("%Y%m%dT%H%M%SZ") + f"-sb3-{mode}.mp4")
    if env.frames:
        imageio.mimsave(path, env.frames, fps=int(1000 / MZ.CONTROL_MS), quality=6, macro_block_size=8)
    print(f"[{mode}] DEMO net-energy {info['E'] - MZ.E0:.2f} ate {info['ate']:.2f} -> {path.name}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
