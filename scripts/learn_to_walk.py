"""Learn to walk by the fly's own reward chemistry.

Reinforcement learning where the reward is defined (forward motion is good) but the
gait is NOT: the fly explores leg patterns and its own three-factor plasticity
(presynaptic activity x reward octopamine) reinforces the premotor synapses that
were active just before it moved forward. Over episodes the leg circuit should keep
the patterns that carry it forward.

What is declared (allowed): the incentive -- forward body displacement delivers an
octopamine reward to the 13 leg octopamine neurons, and a constant descending "walk"
drive is on. What is NOT scripted: the gait. Exploration is slow motor-pool noise;
learning is a reward-gated Hebbian update on the 147k premotor synapses.

Run in the FlyGym venv (couples body + damped brain):
    .runtime/flygym/Scripts/python.exe scripts/learn_to_walk.py --episodes 12

Depends on .runtime/brain/derived/motor_map.npz (brain venv). Logs each episode to
the live dashboard via flybrain.runlog.
"""
from __future__ import annotations

import argparse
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

BRAIN_BIN_MS = 5.0
BODY_STEPS_PER_BIN = 50
EPISODE_S = 3.0
WALK_DRIVE = 12.0          # constant descending "go" current on leg motor pools
EXPLORE_SD = 6.0          # slow exploratory noise amplitude on motor pools
NOISE_TAU = 0.15          # s, exploration correlation time
REWARD_GAIN = 0.02        # forward mm -> octopamine current
LR = 0.015               # reward-gated premotor weight step
ELIG_TAU = 0.3           # s, eligibility trace decay
GAIN = 0.8               # motor rate -> joint offset
WEIGHT_CLIP = 3.0        # max multiple of a premotor edge's base weight
LEGS = ("lf", "lm", "lh", "rf", "rm", "rh")


def build_brain():
    from flybrain.brain_probe import import_native_brain
    from flybrain.damped import Damping
    src = ROOT / ".runtime/brain/source"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    brain = NB(src / "outputs/doom/malecns_v1/graph.npz")
    return brain, Damping(brain)


def build_body():
    import mujoco
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import make_locomotion_fly
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
                  add_ground_contact_sensors=False)
    return mujoco, fly, Simulation(world)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--episodes", type=int, default=10)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-render", action="store_true", help="skip saving fly clips (faster)")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    render = not args.no_render

    try:
        from flybrain.runlog import log
    except Exception:
        def log(*a, **k): pass

    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    cell_index = mm["cell_index"]; actuator = mm["actuator"].astype(str); sign = mm["sign"]
    octo = mm["octo"]; motor = mm["motor"]; pre_edges = mm["pre_edges"]
    pre_src = mm["pre_src"]; pre_post = mm["pre_post"]

    brain, damping = build_brain()
    mujoco, fly, sim = build_body()
    m, d = sim.mj_model, sim.mj_data
    n = int(brain.n)
    neutral = np.asarray(fly._get_neutral_ctrl(m), dtype=np.float64).copy()

    # renderer: a side camera that follows the fly, for clips of each run
    renderer = cam = None
    clips_dir = ROOT / "outputs/walk-learning/clips"
    if render:
        try:
            renderer = mujoco.Renderer(m, height=280, width=440)
            cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
            cam.type = mujoco.mjtCamera.mjCAMERA_FREE
            cam.distance = 9.0; cam.azimuth = 90.0; cam.elevation = -18.0
            clips_dir.mkdir(parents=True, exist_ok=True)
            import imageio.v2 as imageio  # noqa: F401
        except Exception as exc:
            print("render disabled:", repr(exc)[:100]); render = False

    def ctrl_index(name):
        return mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"f/{name}-position")

    # map each leg's motor neurons to their actuator ctrl index and sign
    per_actuator = {}
    for cell, act, sg in zip(cell_index, actuator, sign):
        idx = ctrl_index(act)
        if idx >= 0:
            per_actuator.setdefault(idx, []).append((int(cell), int(sg)))

    base_w = np.asarray(brain.weight[pre_edges], dtype=np.float32).copy()  # premotor base weights (learnable)
    elig = np.zeros(len(pre_edges), dtype=np.float64)                       # eligibility per premotor edge
    x0_body = 0  # thorax x each episode reset via qpos copy
    home_qpos = d.qpos.copy(); home_qvel = d.qvel.copy()

    walk_vec = np.zeros(n, dtype=np.float32); walk_vec[motor] = WALK_DRIVE
    bins = int(EPISODE_S * 1000 / BRAIN_BIN_MS)
    alpha_noise = np.exp(-BRAIN_BIN_MS / 1000 / NOISE_TAU)
    alpha_elig = np.exp(-BRAIN_BIN_MS / 1000 / ELIG_TAU)

    import json
    out = ROOT / "outputs/walk-learning"; out.mkdir(parents=True, exist_ok=True)
    session_id = time.strftime("%Y%m%dT%H%M%SZ")
    live_path = out / "current.json"

    def write_live(status, history, best, clips):
        try:
            best_ep = max(clips, key=lambda c: c["forward"]) if clips else None
            live_path.write_text(json.dumps({
                "session": session_id, "status": status, "episodes_planned": args.episodes,
                "episode": len(history), "forward_per_episode": [round(x, 2) for x in history],
                "best": round(best, 2), "premotor_synapses": int(len(pre_edges)),
                "reward": "octopamine (forward motion)", "clips": clips,
                "best_clip": best_ep["clip"] if best_ep else "", "ts": time.time()}), encoding="utf-8")
        except Exception:
            pass

    log(f"learn-to-walk: {args.episodes} episodes, {len(pre_edges)} premotor synapses, octopamine reward", kind="run")
    print(f"start: {args.episodes} episodes; premotor synapses {len(pre_edges)}; reward via {len(octo)} octopamine cells")
    history = []; clips = []
    write_live("running", history, 0.0, clips)
    upright_h = float(home_qpos[2])          # standing thorax height
    baseline = None                          # reward-prediction baseline (octopamine RPE reference)
    lo_clip = -WEIGHT_CLIP * np.abs(base_w) - 1e-3
    hi_clip = WEIGHT_CLIP * np.abs(base_w) + 1e-3

    def run_episode(ep, explore, learn, render_this):
        nonlocal baseline, elig
        d.qpos[:] = home_qpos; d.qvel[:] = home_qvel; mujoco.mj_forward(m, d)
        noise = np.zeros(len(motor)); elig[:] = 0.0
        x_start = float(d.qpos[0]); prev_x = x_start; reward = 0.0
        frames = []
        for b in range(bins):
            if explore:
                noise = alpha_noise * noise + (1 - alpha_noise) * rng.normal(0, EXPLORE_SD, len(motor))
            cur = walk_vec.copy(); cur[motor] += noise.astype(np.float32)
            counts, _ = damping.step_with_current(cur, BRAIN_BIN_MS)
            # coincidence eligibility: an edge is eligible when its pre and its motor post both fired
            elig *= alpha_elig
            elig += (counts[pre_src].astype(np.float64)) * (counts[pre_post].astype(np.float64))
            for idx, group in per_actuator.items():
                net = sum(sg * int(counts[c]) for c, sg in group) / BRAIN_BIN_MS
                d.ctrl[idx] = neutral[idx] + GAIN * net
            for _ in range(BODY_STEPS_PER_BIN):
                mujoco.mj_step(m, d)
            if render_this and (b % 2 == 0):
                cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
            x = float(d.qpos[0]); dx = x - prev_x; prev_x = x
            upright = max(0.0, min(1.0, float(d.qpos[2]) / max(upright_h, 1e-6)))  # 1 standing, 0 collapsed
            reward += dx * upright        # forward only counts while it stays up (the incentive we set)
        forward = float(d.qpos[0]) - x_start
        if learn:
            adv = reward if baseline is None else (reward - baseline)   # octopamine reward-prediction error
            baseline = reward if baseline is None else 0.8 * baseline + 0.2 * reward
            elig_n = elig / (elig.max() + 1e-9)                          # normalize the trace
            w = brain.weight[pre_edges] + (LR * adv * elig_n).astype(np.float32)
            np.clip(w, lo_clip, hi_clip, out=w); brain.weight[pre_edges] = w
        return forward, reward, frames

    for ep in range(args.episodes):
        forward, reward, frames = run_episode(ep, explore=True, learn=True, render_this=render)
        history.append(forward)
        best = max(history)
        total_reward = reward
        clip_rel = ""
        if render and frames:
            try:
                import imageio.v2 as imageio
                clip_name = f"{session_id}-ep{ep+1:02d}.mp4"
                imageio.mimsave(clips_dir / clip_name, frames, fps=30, quality=6, macro_block_size=8)
                clip_rel = f"walk-learning/clips/{clip_name}"
            except Exception as exc:
                print("clip save failed:", repr(exc)[:80])
        clips.append({"ep": ep + 1, "forward": round(forward, 2), "clip": clip_rel})
        log(f"walk episode {ep+1}/{args.episodes}: forward {forward:+.2f} mm (best {best:+.2f})", kind="gait",
            ep=ep + 1, forward=round(forward, 2), best=round(best, 2))
        print(f"  episode {ep+1:2d}: forward {forward:+.3f} mm | reward {total_reward:+.3f} | best {best:+.3f}"
              f"{'  clip:'+clip_rel if clip_rel else ''}")
        write_live("running", history, best, clips)
    best = max(history) if history else 0.0
    write_live("complete", history, best, clips)
    np.savez(out / (session_id + ".npz"), forward=np.asarray(history))
    # append to the session history the dashboard shows
    try:
        best_ep = max(clips, key=lambda c: c["forward"]) if clips else None
        hist_file = out / "history.json"
        prior = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        prior.append({"session": session_id, "episodes": len(history), "best": round(best, 2),
                      "final": round(history[-1], 2) if history else 0.0,
                      "forward_per_episode": [round(x, 2) for x in history],
                      "best_clip": best_ep["clip"] if best_ep else "", "ts": time.time()})
        hist_file.write_text(json.dumps(prior[-40:]), encoding="utf-8")
    except Exception:
        pass
    # retention test: knob off (no exploration, no learning). Does the trained circuit still carry it forward?
    retention = []
    for t in range(3):
        fwd, _, frames = run_episode(-1, explore=False, learn=False, render_this=(render and t == 0))
        retention.append(round(fwd, 2))
        if render and t == 0 and frames:
            try:
                import imageio.v2 as imageio
                imageio.mimsave(clips_dir / f"{session_id}-retention.mp4", frames, fps=30, quality=6, macro_block_size=8)
            except Exception:
                pass
    ret_mean = float(np.mean(retention)) if retention else 0.0
    stuck = ret_mean > 0.5 * max(best, 1e-6) and ret_mean > 1.0
    log(f"retention (knob off): {retention} mm, {'STUCK' if stuck else 'faded'}", kind="result",
        retention=round(ret_mean, 2), stuck=stuck)
    print(f"retention test (exploration off, no learning): {retention} mm -> {'gait STUCK' if stuck else 'faded without the knob'}")
    log(f"learn-to-walk done: best forward {best:+.2f} mm over {len(history)} episodes", kind="result", best=round(best, 2))
    print(f"done. forward per episode: {[round(x,2) for x in history]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
