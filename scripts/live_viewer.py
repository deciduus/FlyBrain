"""Live viewer: continuously plays the CURRENT training policy and streams it to the
dashboard hero, refreshing every couple seconds as the policy improves.

Training runs headless and fast (6 parallel flies). This decoupled viewer just watches:
it reloads the latest policy whenever the trainer saves it (live_latest.zip), plays one
episode at the current curriculum wall, renders it, and writes the dashboard's
current.json + a fresh clip. So the FlyBrain Live hero shows the fly actually behaving,
updating live, without slowing training.

Auto-launched by scripts/sb3_maze.py. Standalone:
    .runtime/flygym/Scripts/python.exe scripts/live_viewer.py
"""
from __future__ import annotations

import json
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

LATEST = ROOT / "outputs/walk-learning/live_latest.zip"
STATUS = ROOT / "outputs/walk-learning/live_status.json"
CURRENT = ROOT / "outputs/walk-learning/current.json"
CLIPS = ROOT / "outputs/walk-learning/clips"


def main() -> int:
    import mujoco  # noqa
    from stable_baselines3 import PPO
    import imageio.v2 as imageio
    import scripts.sb3_maze as S
    import scripts.maze_feed as MZ

    CLIPS.mkdir(parents=True, exist_ok=True)
    model = None; last_mtime = 0.0; slot = 0; curve = []
    print("[viewer] live viewer up; waiting for a policy to watch...", flush=True)
    while True:
        try:
            if not LATEST.exists():
                time.sleep(1.0); continue
            mt = LATEST.stat().st_mtime
            if model is None or mt != last_mtime:
                try:
                    model = PPO.load(str(LATEST)); last_mtime = mt
                except Exception:
                    time.sleep(0.5); continue           # mid-write; retry
            st = {}
            try:
                st = json.loads(STATUS.read_text(encoding="utf-8"))
            except Exception:
                pass
            wall = float(st.get("wall", MZ.WALL_HALF_Y)); steps = int(st.get("timesteps", 0))
            env = S.FeedingMazeEnv(wall_half_y=wall, food_mode="behind", record=True)
            obs, _ = env.reset(seed=int(time.time()) % 100000); done = False
            while not done:
                act, _ = model.predict(obs, deterministic=True)
                obs, r, term, trunc, info = env.step(act); done = term or trunc
            net = float(info["E"] - MZ.E0)
            curve.append(round(net, 2)); curve = curve[-40:]
            slot = (slot + 1) % 3
            name = f"live_{slot}.mp4"
            if env.frames:
                imageio.mimsave(CLIPS / name, env.frames, fps=int(1000 / MZ.CONTROL_MS), quality=5, macro_block_size=8)
            CURRENT.write_text(json.dumps({
                "status": "running", "ts": time.time(),
                "reward": f"maze wall {wall:.1f}  (SB3 PPO, {steps//1000}k steps)",
                "episode": len(curve), "episodes_planned": 40,
                "best": round(net, 1), "premotor_synapses": 147351,
                "best_clip": f"walk-learning/clips/{name}",
                "forward_per_episode": curve,
            }), encoding="utf-8")
        except Exception as e:
            print(f"[viewer] {e}", flush=True); time.sleep(1.0)
        time.sleep(0.3)


if __name__ == "__main__":
    raise SystemExit(main())
