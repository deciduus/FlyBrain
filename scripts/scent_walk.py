"""Minimum viable environment: a fly chemotaxis assay.

The reward is not "move forward" (shallow, directionless). It is "get closer to a
sugar source you can smell" -- the classic fly experiment. A scent source sits in
the arena; the fly's left and right antennal receptors are driven by the odor
concentration at each side, so the brain gets a directional smell. Reward is the
distance closed to the source while upright. A population of flies (evolution
strategies) is trained on it, so the gait emerges as a means to reach food, and the
brain must actually use the smell (the source moves each episode).

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/scent_walk.py --generations 20 --pop 12 --workers 6

This is the biological-experiment MVE; it scales toward a modeled fly life (food,
threats, day/night) by adding sources and valences.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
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

BRAIN_BIN_MS = 5.0
BODY_STEPS_PER_BIN = 50
EPISODE_S = 4.0
WALK_DRIVE = 12.0
GAIN = 0.8
SIGMA = 0.6
LR = 0.35
WEIGHT_CLIP = 3.0
SOURCE_DIST = 25.0        # mm, how far the sugar sits from the start
ODOR_SCALE = 18.0         # mm, concentration falloff
ODOR_DRIVE = 8.0          # ORN current at the source
ANTENNA_HALF = 0.15       # mm, half-separation of the two antennae

_W = None


def _worker_init():
    global _W
    from flybrain.brain_probe import import_native_brain
    from flybrain.damped import Damping
    import mujoco
    from flygym import Simulation
    from flygym.compose import FlatGroundWorld
    from flygym.anatomy import ContactBodiesPreset
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import make_locomotion_fly
    try:
        from flybrain.shared_graph import lower_process_priority
        lower_process_priority()
    except Exception:
        pass
    src = ROOT / ".runtime/brain/source"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    brain = NB(src / "outputs/doom/malecns_v1/graph.npz")
    damping = Damping(brain)
    fly = make_locomotion_fly(name="f", add_adhesion=True)
    world = FlatGroundWorld()
    world.add_fly(fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
                  add_ground_contact_sensors=False)
    sim = Simulation(world); m, d = sim.mj_model, sim.mj_data
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    cell_index = mm["cell_index"]; actuator = mm["actuator"].astype(str); sign = mm["sign"]
    neutral = np.asarray(fly._get_neutral_ctrl(m), dtype=np.float64).copy()
    per_actuator = {}
    for cell, act, sg in zip(cell_index, actuator, sign):
        idx = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"f/{act}-position")
        if idx >= 0:
            per_actuator.setdefault(idx, []).append((int(cell), int(sg)))
    walk_vec = np.zeros(int(brain.n), dtype=np.float32); walk_vec[mm["motor"]] = WALK_DRIVE
    _W = dict(mujoco=mujoco, fly=fly, sim=sim, m=m, d=d, brain=brain, damping=damping,
              pre_edges=mm["pre_edges"], base_w=np.asarray(brain.weight[mm["pre_edges"]], np.float32).copy(),
              per_actuator=per_actuator, neutral=neutral, walk_vec=walk_vec,
              ornL=mm["ornL"], ornR=mm["ornR"], home_qpos=d.qpos.copy(), home_qvel=d.qvel.copy(),
              n=int(brain.n), bins=int(EPISODE_S * 1000 / BRAIN_BIN_MS), upright_h=float(d.qpos[2]))


def _heading(quat):
    """Fly forward (x,y) unit vector and left-normal from the body quaternion (w,x,y,z)."""
    w, x, y, z = quat
    fx = 1 - 2 * (y * y + z * z); fy = 2 * (x * y + w * z)
    nrm = (fx * fx + fy * fy) ** 0.5 + 1e-9
    fx, fy = fx / nrm, fy / nrm
    return (fx, fy), (-fy, fx)  # forward, left


def evaluate(delta_w, source_xy, render=False):
    c = _W; mujoco = c["mujoco"]; m = c["m"]; d = c["d"]; damping = c["damping"]; brain = c["brain"]
    w = c["base_w"] + delta_w.astype(np.float32)
    lo = -WEIGHT_CLIP * np.abs(c["base_w"]) - 1e-3; hi = WEIGHT_CLIP * np.abs(c["base_w"]) + 1e-3
    np.clip(w, lo, hi, out=w); brain.weight[c["pre_edges"]] = w
    d.qpos[:] = c["home_qpos"]; d.qvel[:] = c["home_qvel"]; mujoco.mj_forward(m, d)
    sx, sy = source_xy
    def dist():
        return ((d.qpos[0] - sx) ** 2 + (d.qpos[1] - sy) ** 2) ** 0.5
    prev_d = dist(); reward = 0.0; frames = []
    drive = c["walk_vec"].copy()
    renderer = cam = None
    if render:
        renderer = mujoco.Renderer(m, height=280, width=440)
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 11.0; cam.azimuth = 90.0; cam.elevation = -30.0
    for b in range(c["bins"]):
        # bilateral smell: concentration at each antenna, driving that side's ORNs
        (fx, fy), (lx, ly) = _heading(d.qpos[3:7])
        hx, hy = float(d.qpos[0]) + fx * 0.3, float(d.qpos[1]) + fy * 0.3  # head position
        for anten, pool in ((+ANTENNA_HALF, c["ornL"]), (-ANTENNA_HALF, c["ornR"])):
            ax, ay = hx + lx * anten, hy + ly * anten
            dd = ((ax - sx) ** 2 + (ay - sy) ** 2) ** 0.5
            conc = ODOR_DRIVE * np.exp(-(dd * dd) / (2 * ODOR_SCALE * ODOR_SCALE))
            drive[pool] = c["walk_vec"][pool] + np.float32(conc)
        counts, _ = damping.step_with_current(drive, BRAIN_BIN_MS)
        for idx, group in c["per_actuator"].items():
            net = sum(sg * int(counts[cc]) for cc, sg in group) / BRAIN_BIN_MS
            d.ctrl[idx] = c["neutral"][idx] + GAIN * net
        for _ in range(BODY_STEPS_PER_BIN):
            mujoco.mj_step(m, d)
        if render and b % 2 == 0:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
        now_d = dist(); closed = prev_d - now_d; prev_d = now_d
        upright = max(0.0, min(1.0, float(d.qpos[2]) / max(c["upright_h"], 1e-6)))
        reward += closed * upright                 # reward = distance closed to the sugar, while upright
    return {"fitness": float(reward), "closed": float(dist_start := (((c["home_qpos"][0] - sx) ** 2 + (c["home_qpos"][1] - sy) ** 2) ** 0.5) - dist()), "frames": frames}


def _eval(args):
    seed, center, sigma, base_scale, source_xy = args
    delta = center + sigma * np.random.default_rng(int(seed)).standard_normal(len(center)) * base_scale
    r = evaluate(delta.astype(np.float32), source_xy)
    return {"fitness": r["fitness"], "closed": r["closed"], "seed": int(seed)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generations", type=int, default=15)
    ap.add_argument("--pop", type=int, default=12)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    try:
        from flybrain.runlog import log
    except Exception:
        def log(*a, **k): pass
    out = ROOT / "outputs/walk-learning"; out.mkdir(parents=True, exist_ok=True)
    clips_dir = out / "clips"; clips_dir.mkdir(exist_ok=True)
    session_id = time.strftime("%Y%m%dT%H%M%SZ") + "-scent"
    live = out / "current.json"
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    ne = len(mm["pre_edges"])
    g = np.load(ROOT / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz")
    base_scale = np.abs(g["weight"][mm["pre_edges"]]).astype(np.float32) + 0.1
    center = np.zeros(ne, dtype=np.float64)
    rng = np.random.default_rng(args.seed)
    log(f"scent-walk MVE: chemotaxis, pop {args.pop} x {args.generations} gens", kind="run")
    print(f"chemotaxis MVE: population {args.pop}, generations {args.generations}, workers {args.workers}")
    best_curve = []; history_clips = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_worker_init) as pool:
        for gen in range(args.generations):
            ang = rng.uniform(-0.6, 0.6)  # source ahead, offset each generation so the fly must use the smell
            source_xy = (SOURCE_DIST * np.cos(ang), SOURCE_DIST * np.sin(ang))
            seeds = rng.integers(0, 2**31 - 1, size=args.pop)
            results = list(pool.map(_eval, [(int(s), center.copy(), SIGMA, base_scale, source_xy) for s in seeds]))
            fit = np.array([r["fitness"] for r in results]); closed = np.array([r["closed"] for r in results])
            adv = (fit - fit.mean()) / (fit.std() + 1e-8)
            step = np.zeros(ne)
            for s, a in zip(seeds, adv):
                step += a * (np.random.default_rng(int(s)).standard_normal(ne) * base_scale)
            center += (LR / (args.pop * SIGMA)) * step
            best_i = int(np.argmax(fit)); best_closed = float(closed[best_i])
            best_curve.append(round(best_closed, 2))
            clip_rel = ""
            try:
                if _W is None:
                    _worker_init()
                r = evaluate(center + SIGMA * np.random.default_rng(int(seeds[best_i])).standard_normal(ne) * base_scale,
                             source_xy, render=True)
                if r["frames"]:
                    import imageio.v2 as imageio
                    cn = f"{session_id}-gen{gen+1:02d}.mp4"
                    imageio.mimsave(clips_dir / cn, r["frames"], fps=30, quality=6, macro_block_size=8)
                    clip_rel = f"walk-learning/clips/{cn}"
            except Exception as exc:
                print("render failed:", repr(exc)[:80])
            history_clips.append({"ep": gen + 1, "forward": round(best_closed, 2), "clip": clip_rel})
            live.write_text(json.dumps({
                "session": session_id, "status": "running", "episodes_planned": args.generations,
                "episode": gen + 1, "forward_per_episode": best_curve, "best": round(max(best_curve), 2),
                "premotor_synapses": int(ne), "reward": "chemotaxis: distance closed to sugar (bilateral smell)",
                "clips": history_clips, "best_clip": clip_rel, "ts": time.time()}), encoding="utf-8")
            log(f"gen {gen+1}: best closed {best_closed:+.2f} mm toward sugar (pop mean {closed.mean():+.2f})",
                kind="gait", gen=gen + 1, closed=round(best_closed, 2))
            print(f"  gen {gen+1:2d}: best closed {best_closed:+.2f} mm | pop mean {closed.mean():+.2f}")
    try:
        best_clip = max(history_clips, key=lambda c: c["forward"])["clip"] if history_clips else ""
        hist_file = out / "history.json"
        prior = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        prior.append({"session": session_id, "episodes": len(best_curve), "best": round(max(best_curve), 2),
                      "final": best_curve[-1] if best_curve else 0.0, "forward_per_episode": best_curve,
                      "best_clip": best_clip, "ts": time.time()})
        hist_file.write_text(json.dumps(prior[-40:]), encoding="utf-8")
        live.write_text(json.dumps(json.loads(live.read_text()) | {"status": "complete"}), encoding="utf-8")
    except Exception:
        pass
    log(f"scent-walk done: best closed {max(best_curve) if best_curve else 0:+.2f} mm toward sugar", kind="result")
    print(f"done. best distance closed per generation: {best_curve}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
