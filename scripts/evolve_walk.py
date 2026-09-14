"""Learn to walk by a population of flies (evolution strategies).

One fly changing 147k synapses from a single score is too noisy (see
docs/findings, learn_to_walk). Here a whole population of flies is tried each
generation, every one a small random variant of the premotor weights. Flies
that move forward while staying upright are kept, and the next generation is
bred from a reward-weighted average of the variants. The incentive is defined
(forward + upright); the gait is not. This is evolution over the real body and
the real brain, and it parallelizes across the machine.

Run in the FlyGym venv:
    .runtime/flygym/Scripts/python.exe scripts/evolve_walk.py --generations 20 --pop 12 --workers 6

Writes generation progress + the best fly's clip to outputs/walk-learning/ so the
live dashboard shows the population improving.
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
EPISODE_S = 3.0
WALK_DRIVE = 12.0
GAIN = 0.8
SIGMA = 0.6            # weight-perturbation scale (multiples of a premotor edge's base magnitude)
LR = 0.35             # ES step toward the reward-weighted variant average
WEIGHT_CLIP = 3.0

_W = None  # per-worker persistent state (brain, body, mapping, base weights)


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
    pre_edges = mm["pre_edges"]; motor = mm["motor"]
    neutral = np.asarray(fly._get_neutral_ctrl(m), dtype=np.float64).copy()
    per_actuator = {}
    for cell, act, sg in zip(cell_index, actuator, sign):
        idx = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_ACTUATOR, f"f/{act}-position")
        if idx >= 0:
            per_actuator.setdefault(idx, []).append((int(cell), int(sg)))
    walk_vec = np.zeros(int(brain.n), dtype=np.float32); walk_vec[motor] = WALK_DRIVE
    _W = dict(mujoco=mujoco, fly=fly, sim=sim, m=m, d=d, brain=brain, damping=damping,
              pre_edges=pre_edges, base_w=np.asarray(brain.weight[pre_edges], np.float32).copy(),
              per_actuator=per_actuator, motor=motor, neutral=neutral, walk_vec=walk_vec,
              home_qpos=d.qpos.copy(), home_qvel=d.qvel.copy(), n=int(brain.n),
              bins=int(EPISODE_S * 1000 / BRAIN_BIN_MS), upright_h=float(d.qpos[2]))


def evaluate(delta_w: np.ndarray, render: bool = False) -> dict:
    """Apply base + delta to the premotor weights and run one episode; return fitness (forward*upright)."""
    c = _W; mujoco = c["mujoco"]; m = c["m"]; d = c["d"]; damping = c["damping"]; brain = c["brain"]
    w = c["base_w"] + delta_w.astype(np.float32)
    lo = -WEIGHT_CLIP * np.abs(c["base_w"]) - 1e-3; hi = WEIGHT_CLIP * np.abs(c["base_w"]) + 1e-3
    np.clip(w, lo, hi, out=w); brain.weight[c["pre_edges"]] = w
    d.qpos[:] = c["home_qpos"]; d.qvel[:] = c["home_qvel"]; mujoco.mj_forward(m, d)
    x_start = float(d.qpos[0]); prev_x = x_start; fit = 0.0; frames = []
    renderer = cam = None
    if render:
        renderer = mujoco.Renderer(m, height=280, width=440)
        cam = mujoco.MjvCamera(); mujoco.mjv_defaultCamera(cam)
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE; cam.distance = 9.0; cam.azimuth = 90.0; cam.elevation = -18.0
    for b in range(c["bins"]):
        counts, _ = damping.step_with_current(c["walk_vec"], BRAIN_BIN_MS)
        for idx, group in c["per_actuator"].items():
            net = sum(sg * int(counts[cc]) for cc, sg in group) / BRAIN_BIN_MS
            d.ctrl[idx] = c["neutral"][idx] + GAIN * net
        for _ in range(BODY_STEPS_PER_BIN):
            mujoco.mj_step(m, d)
        if render and b % 2 == 0:
            cam.lookat[:] = d.qpos[:3]; renderer.update_scene(d, cam); frames.append(renderer.render().copy())
        x = float(d.qpos[0]); dx = x - prev_x; prev_x = x
        upright = max(0.0, min(1.0, float(d.qpos[2]) / max(c["upright_h"], 1e-6)))
        fit += dx * upright
    forward = float(d.qpos[0]) - x_start
    return {"fitness": float(fit), "forward": float(forward), "frames": frames}


def _eval_seed(args):
    seed, sigma, base_scale = args
    rng = np.random.default_rng(seed)
    delta = (sigma * rng.standard_normal(len(_W["base_w"])).astype(np.float32)) * base_scale
    r = evaluate(delta); r["seed"] = int(seed); return {k: v for k, v in r.items() if k != "frames"}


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
    session_id = time.strftime("%Y%m%dT%H%M%SZ") + "-evo"
    live = out / "current.json"

    # base magnitude for scaling perturbations to each edge (loaded once here for the ES centre)
    mm = np.load(ROOT / ".runtime/brain/derived/motor_map.npz", allow_pickle=False)
    ne = len(mm["pre_edges"])
    g = np.load(ROOT / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz")
    base_scale = np.abs(g["weight"][mm["pre_edges"]]).astype(np.float32) + 0.1
    center = np.zeros(ne, dtype=np.float64)  # ES centre offset from base weights
    rng = np.random.default_rng(args.seed)

    log(f"evolve-walk: pop {args.pop} x {args.generations} gens, {args.workers} parallel flies", kind="run")
    print(f"population {args.pop}, generations {args.generations}, workers {args.workers}, {ne} premotor synapses")
    best_curve = []; history_clips = []
    with ProcessPoolExecutor(max_workers=args.workers, initializer=_worker_init) as pool:
        for gen in range(args.generations):
            seeds = rng.integers(0, 2**31 - 1, size=args.pop)
            results = list(pool.map(_eval_seed_center, [(int(s), center.copy(), SIGMA, base_scale) for s in seeds]))
            fit = np.array([r["fitness"] for r in results], dtype=np.float64)
            fwd = np.array([r["forward"] for r in results], dtype=np.float64)
            # ES update of the centre: reward-weighted average of the perturbations
            adv = (fit - fit.mean()) / (fit.std() + 1e-8)
            step = np.zeros(ne, dtype=np.float64)
            for s, a in zip(seeds, adv):
                step += a * (np.random.default_rng(int(s)).standard_normal(ne) * base_scale)
            center += (LR / (args.pop * SIGMA)) * step
            best_i = int(np.argmax(fit)); best_fit = float(fit[best_i]); best_fwd = float(fwd[best_i])
            best_curve.append(round(best_fwd, 2))
            # render the best fly of this generation (in the master process)
            clip_rel = ""
            try:
                if _W is None:
                    _worker_init()
                r = evaluate(center + SIGMA * np.random.default_rng(int(seeds[best_i])).standard_normal(ne) * base_scale, render=True)
                if r["frames"]:
                    import imageio.v2 as imageio
                    cn = f"{session_id}-gen{gen+1:02d}.mp4"
                    imageio.mimsave(clips_dir / cn, r["frames"], fps=30, quality=6, macro_block_size=8)
                    clip_rel = f"walk-learning/clips/{cn}"
            except Exception as exc:
                print("render failed:", repr(exc)[:80])
            history_clips.append({"ep": gen + 1, "forward": round(best_fwd, 2), "clip": clip_rel})
            best_overall = max(best_curve)
            live.write_text(json.dumps({
                "session": session_id, "status": "running", "episodes_planned": args.generations,
                "episode": gen + 1, "forward_per_episode": best_curve, "best": round(best_overall, 2),
                "premotor_synapses": int(ne), "reward": "octopamine (forward + upright), population ES",
                "clips": history_clips, "best_clip": clip_rel, "ts": time.time()}), encoding="utf-8")
            log(f"gen {gen+1}/{args.generations}: best forward {best_fwd:+.2f} mm (pop mean {fwd.mean():+.2f})",
                kind="gait", gen=gen + 1, best=round(best_fwd, 2), mean=round(float(fwd.mean()), 2))
            print(f"  gen {gen+1:2d}: best forward {best_fwd:+.2f} mm | pop mean {fwd.mean():+.2f} | fitness {best_fit:+.2f}")
    # session history
    try:
        best_overall = max(best_curve) if best_curve else 0.0
        best_clip = max(history_clips, key=lambda c: c["forward"])["clip"] if history_clips else ""
        hist_file = out / "history.json"
        prior = json.loads(hist_file.read_text(encoding="utf-8")) if hist_file.exists() else []
        prior.append({"session": session_id, "episodes": len(best_curve), "best": round(best_overall, 2),
                      "final": best_curve[-1] if best_curve else 0.0, "forward_per_episode": best_curve,
                      "best_clip": best_clip, "ts": time.time()})
        hist_file.write_text(json.dumps(prior[-40:]), encoding="utf-8")
        live.write_text(json.dumps(json.loads(live.read_text()) | {"status": "complete"}), encoding="utf-8")
    except Exception:
        pass
    log(f"evolve-walk done: best forward {max(best_curve) if best_curve else 0:+.2f} mm", kind="result")
    print(f"done. best forward per generation: {best_curve}")
    return 0


def _eval_seed_center(args):
    seed, center, sigma, base_scale = args
    delta = center + sigma * np.random.default_rng(int(seed)).standard_normal(len(center)) * base_scale
    r = evaluate(delta.astype(np.float32)); return {"fitness": r["fitness"], "forward": r["forward"], "seed": int(seed)}


if __name__ == "__main__":
    raise SystemExit(main())
