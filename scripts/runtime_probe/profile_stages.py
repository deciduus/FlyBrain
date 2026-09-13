"""Measure where time is spent in a short full-fidelity controller loop."""

from __future__ import annotations

import json
from pathlib import Path
import time

import numpy as np

from smoke_flygym import OUTPUT_DIR, SIGNALS, make_simulation, reset_trial
from flygym_demo.complex_terrain import (
    HybridControllerObservation,
    apply_locomotion_action,
)


def main() -> None:
    fly, _camera, sim, renderer, preprogrammed, controller, _thorax_idx = (
        make_simulation(render=True)
    )
    reset_trial(fly, sim, preprogrammed, controller)
    duration_s = 0.1
    n_steps = int(duration_s / sim.timestep)
    stages_ns = {
        "observation": 0,
        "controller": 0,
        "apply_action": 0,
        "physics_step": 0,
        "render": 0,
    }
    frames = 0
    process_started = time.perf_counter_ns()
    for _ in range(n_steps):
        started = time.perf_counter_ns()
        obs = HybridControllerObservation.from_sim(sim, fly.name)
        ended = time.perf_counter_ns()
        stages_ns["observation"] += ended - started

        started = ended
        action = controller.step(SIGNALS["forward"], obs)
        ended = time.perf_counter_ns()
        stages_ns["controller"] += ended - started

        started = ended
        apply_locomotion_action(sim, fly.name, action)
        ended = time.perf_counter_ns()
        stages_ns["apply_action"] += ended - started

        started = ended
        sim.step()
        ended = time.perf_counter_ns()
        stages_ns["physics_step"] += ended - started

        started = ended
        frames += int(sim.render_as_needed())
        stages_ns["render"] += time.perf_counter_ns() - started

    total_ns = time.perf_counter_ns() - process_started
    process = {
        "duration_s": duration_s,
        "steps": n_steps,
        "frames": frames,
        "total_wall_s": total_ns / 1e9,
        "realtime_factor": duration_s / (total_ns / 1e9),
        "process_rss_mb": __import__("psutil").Process().memory_info().rss / 1e6,
        "stages": {
            name: {
                "total_s": elapsed / 1e9,
                "mean_us_per_physics_step": elapsed / n_steps / 1e3,
                "percent_of_loop": elapsed / total_ns * 100,
            }
            for name, elapsed in stages_ns.items()
        },
        "note": (
            "Render cost is amortized across physics steps; OpenGL graphics device "
            "selection is not inferred. Percentages include Python call overhead."
        ),
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "stage_profile.json").write_text(
        json.dumps(process, indent=2), encoding="utf-8"
    )
    renderer.close()
    print(json.dumps(process, indent=2))


if __name__ == "__main__":
    main()
