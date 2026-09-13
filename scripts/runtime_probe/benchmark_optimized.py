"""Compare the upstream and optimized controllers in identical simulations."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = PROJECT_ROOT / "outputs" / "probe"
CACHE_DIR = PROJECT_ROOT / ".runtime" / ".cache"
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(CACHE_DIR / "flygym_assets"))
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_DIR / "matplotlib"))
os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE_DIR / "numba"))
sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np
import psutil

from flybrain.controller import FastHybridTurningController, FastObservationReader
from flygym_demo.complex_terrain import (
    HybridControllerObservation,
    apply_locomotion_action,
)
from smoke_flygym import SIGNALS, make_simulation, reset_trial


DURATION_S = 0.5


def run_trial(control: str, implementation: str) -> dict:
    fly, _camera, sim, _renderer, preprogrammed, reference, thorax_idx = (
        make_simulation(render=False)
    )
    reset_trial(fly, sim, preprogrammed, reference)
    start_position = sim.get_body_positions(fly.name)[thorax_idx].copy()
    n_steps = int(DURATION_S / sim.timestep)
    fast = None
    reader = None
    warm_s = 0.0
    if implementation == "optimized":
        fast = FastHybridTurningController(sim.timestep, preprogrammed)
        reader = FastObservationReader(sim, fly)
        warm_started = time.perf_counter()
        fast.step(SIGNALS["forward"], *reader.read())
        warm_s = time.perf_counter() - warm_started
        fast.reset(seed=0)

    started = time.perf_counter()
    for _ in range(n_steps):
        if implementation == "upstream":
            observation = HybridControllerObservation.from_sim(sim, fly.name)
            action = reference.step(SIGNALS[control], observation)
            apply_locomotion_action(sim, fly.name, action)
        else:
            observation = reader.read()
            joint_angles, adhesion = fast.step(SIGNALS[control], *observation)
            reader.apply(joint_angles, adhesion)
        sim.step()
    wall_s = time.perf_counter() - started
    end_position = sim.get_body_positions(fly.name)[thorax_idx].copy()
    displacement = end_position - start_position
    return {
        "implementation": implementation,
        "control": control,
        "duration_s": DURATION_S,
        "steps": n_steps,
        "wall_s": wall_s,
        "jit_warm_s": warm_s,
        "realtime_factor": DURATION_S / wall_s,
        "end_position_mm": end_position.tolist(),
        "displacement_mm": displacement.tolist(),
        "planar_distance_mm": float(np.linalg.norm(displacement[:2])),
    }


def main() -> None:
    controls = ("forward", "left", "right", "idle")
    results = []
    for control in controls:
        results.append(run_trial(control, "upstream"))
        results.append(run_trial(control, "optimized"))
    results.append(run_trial("forward", "optimized"))

    comparisons = {}
    for control in controls:
        baseline = next(
            item
            for item in results
            if item["control"] == control and item["implementation"] == "upstream"
        )
        optimized = next(
            item
            for item in results
            if item["control"] == control and item["implementation"] == "optimized"
        )
        baseline_end = np.asarray(baseline["end_position_mm"])
        optimized_end = np.asarray(optimized["end_position_mm"])
        comparisons[control] = {
            "speedup": baseline["wall_s"] / optimized["wall_s"],
            "endpoint_delta_mm": (optimized_end - baseline_end).tolist(),
            "endpoint_error_mm": float(np.linalg.norm(optimized_end - baseline_end)),
        }

    optimized_forwards = [
        np.asarray(item["end_position_mm"])
        for item in results
        if item["control"] == "forward" and item["implementation"] == "optimized"
    ]
    report = {
        "mode": "same process, fresh fixed-seed simulation per trial",
        "physics_timestep_s": 1e-4,
        "controller_timestep_s": 1e-4,
        "process_rss_mb_after_trials": psutil.Process().memory_info().rss / 1e6,
        "results": results,
        "comparisons": comparisons,
        "optimized_repeat_forward_endpoint_delta_mm": (
            optimized_forwards[1] - optimized_forwards[0]
        ).tolist(),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "optimized_benchmark.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
