"""Small correctness probe for the pinned DOOMFLY native neural API.

This intentionally uses a six-cell toy CSR graph rather than the full MaleCNS
graph.  It checks observable contracts that a local port must preserve:
signed conductance, the documented 1.8 ms transmission delay, refractory
spacing, dense/native agreement, and deterministic fresh-instance reset.

The upstream package is loaded from ``--source-root``.  The native library is
selected with ``--native-library`` or ``DOOM_KERNEL_PATH`` before importing
``doom.native``.  No runtime application code is imported.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np


DT_MS = 0.1
DELAY_STEPS = 18
REFRACTORY_STEPS = 22


def make_graph(path: Path) -> Path:
    """Create one driven presynaptic cell with positive and negative targets."""
    graph = path / "toy-brain.npz"
    # Cell 0 is the tonic lamina source.  It connects to cell 1 with a
    # positive weight and cell 2 with a negative weight.  The other cells are
    # intentionally isolated, making the sign and delay observations local.
    np.savez(
        graph,
        ptr=np.array([0, 2, 2, 2, 2, 2, 2], dtype=np.int64),
        post=np.array([1, 2], dtype=np.int32),
        weight=np.array([20.0, -20.0], dtype=np.float32),
        ids=np.arange(6, dtype=np.int64),
        retina=np.empty(0, dtype=np.int32),
        uv=np.empty((0, 2), dtype=np.float32),
        lamina=np.array([0], dtype=np.int32),
        sugar=np.empty(0, dtype=np.int32),
        superclass=np.array(["test"] * 6),
    )
    return graph


def trace(Brain, graph: Path, steps: int = 180):
    brain = Brain(graph)
    rows = []
    for _ in range(steps):
        before_g = brain.g.copy()
        counts, _ = brain.step(np.empty(0), DT_MS, lamina_bias=30.0)
        rows.append(
            {
                "counts": counts.copy(),
                "g_before": before_g,
                "g_after": brain.g.copy(),
                "v": brain.v.copy(),
                "refractory": brain.refractory.copy(),
            }
        )
    return brain, rows


def assert_contract(rows, label: str) -> dict:
    counts = np.asarray([r["counts"] for r in rows])
    g_before = np.asarray([r["g_before"] for r in rows])
    g_after = np.asarray([r["g_after"] for r in rows])

    source_spikes = np.flatnonzero(counts[:, 0] > 0)
    if len(source_spikes) < 2:
        raise AssertionError(f"{label}: tonic source did not produce two spikes")
    gaps = np.diff(source_spikes)
    if np.any(gaps < REFRACTORY_STEPS):
        raise AssertionError(
            f"{label}: source spike gap below refractory bound: {gaps.tolist()}"
        )

    # The first conductance transition in each target identifies delivery of
    # the first source spike.  It must be exactly 18 dt intervals later.
    source_tick = int(source_spikes[0])
    positive_changes = np.flatnonzero(np.abs(g_after[:, 1] - g_before[:, 1]) > 1e-6)
    negative_changes = np.flatnonzero(np.abs(g_after[:, 2] - g_before[:, 2]) > 1e-6)
    if len(positive_changes) == 0 or len(negative_changes) == 0:
        raise AssertionError(f"{label}: no target conductance delivery observed")
    arrival_tick = int(positive_changes[0])
    if arrival_tick - source_tick != DELAY_STEPS:
        raise AssertionError(
            f"{label}: expected {DELAY_STEPS}-step delay, got "
            f"source={source_tick}, arrival={arrival_tick}"
        )
    if g_after[arrival_tick, 1] - g_before[arrival_tick, 1] <= 0:
        raise AssertionError(f"{label}: positive edge did not increase conductance")
    if g_after[arrival_tick, 2] - g_before[arrival_tick, 2] >= 0:
        raise AssertionError(f"{label}: negative edge did not decrease conductance")

    return {
        "source_spike_ticks": source_spikes.tolist(),
        "source_gap_min_steps": int(gaps.min()),
        "first_source_tick": source_tick,
        "first_arrival_tick": arrival_tick,
        "arrival_delay_steps": arrival_tick - source_tick,
        "positive_delta_g": float(g_after[arrival_tick, 1] - g_before[arrival_tick, 1]),
        "negative_delta_g": float(g_after[arrival_tick, 2] - g_before[arrival_tick, 2]),
    }


def compare_traces(dense_rows, native_rows):
    if len(dense_rows) != len(native_rows):
        raise AssertionError("dense/native trace lengths differ")
    for tick, (dense, native) in enumerate(zip(dense_rows, native_rows)):
        np.testing.assert_array_equal(
            dense["counts"], native["counts"], err_msg=f"spike counts at tick {tick}"
        )
        np.testing.assert_allclose(
            dense["v"], native["v"], atol=0.002, rtol=0,
            err_msg=f"voltage at tick {tick}",
        )
        np.testing.assert_allclose(
            dense["g_after"], native["g_after"], atol=0.002, rtol=0,
            err_msg=f"conductance at tick {tick}",
        )


def assert_incoming_refractory(Brain, graph: Path, label: str) -> dict:
    """Verify a queued event is ignored while the target is refractory."""
    blocked = Brain(graph)
    control = Brain(graph)
    source_tick = None
    blocked_deltas = {}
    control_deltas = {}
    for tick in range(100):
        blocked_before = float(blocked.g[1])
        control_before = float(control.g[1])
        blocked_counts, _ = blocked.step(np.empty(0), DT_MS, lamina_bias=30.0)
        control_counts, _ = control.step(np.empty(0), DT_MS, lamina_bias=30.0)
        blocked_deltas[tick] = float(blocked.g[1]) - blocked_before
        control_deltas[tick] = float(control.g[1]) - control_before
        if source_tick is None and blocked_counts[0] > 0:
            source_tick = tick
            # The source spike has already been queued.  Force only the
            # target into the declared 22-step refractory interval before the
            # delayed event arrives, leaving the matched control untouched.
            blocked.refractory[1] = REFRACTORY_STEPS
    if source_tick is None:
        raise AssertionError(f"{label}: no source spike for refractory probe")
    arrival_tick = source_tick + DELAY_STEPS
    if blocked_deltas.get(arrival_tick, 0.0) != 0.0:
        raise AssertionError(
            f"{label}: queued input changed refractory target at tick {arrival_tick}"
        )
    if control_deltas.get(arrival_tick, 0.0) <= 0.0:
        raise AssertionError(
            f"{label}: matched non-refractory target did not receive queued input"
        )
    return {
        "source_tick": source_tick,
        "arrival_tick": arrival_tick,
        "blocked_delta_g": blocked_deltas[arrival_tick],
        "control_delta_g": control_deltas[arrival_tick],
        "forced_refractory_steps": REFRACTORY_STEPS,
    }


def run(args) -> dict:
    source_root = Path(args.source_root).resolve()
    if not (source_root / "doom" / "engine.py").is_file():
        raise FileNotFoundError(f"DOOMFLY source root missing doom/engine.py: {source_root}")
    sys.path.insert(0, str(source_root))

    native_path = args.native_library or os.environ.get("DOOM_KERNEL_PATH")
    if native_path:
        os.environ["DOOM_KERNEL_PATH"] = str(Path(native_path).resolve())
    if not native_path:
        raise RuntimeError("Pass --native-library or set DOOM_KERNEL_PATH")

    from doom.engine import Brain as DenseBrain
    from doom.native import NativeBrain

    with tempfile.TemporaryDirectory(prefix="flybrain-toy-") as tmp:
        graph = make_graph(Path(tmp))
        dense, dense_rows = trace(DenseBrain, graph)
        native, native_rows = trace(NativeBrain, graph)
        dense_summary = assert_contract(dense_rows, "dense")
        native_summary = assert_contract(native_rows, "native")
        compare_traces(dense_rows, native_rows)
        dense_refractory = assert_incoming_refractory(DenseBrain, graph, "dense")
        native_refractory = assert_incoming_refractory(NativeBrain, graph, "native")

        # Reconstructing a fresh graph is the upstream reset contract.  The
        # same stimulus must reproduce every observable trace exactly.
        repeat, repeat_rows = trace(NativeBrain, graph)
        for tick, (left, right) in enumerate(zip(native_rows, repeat_rows)):
            np.testing.assert_array_equal(
                left["counts"], right["counts"], err_msg=f"repeat counts at tick {tick}"
            )
            np.testing.assert_array_equal(
                left["v"], right["v"], err_msg=f"repeat voltage at tick {tick}"
            )
            np.testing.assert_array_equal(
                left["g_after"], right["g_after"], err_msg=f"repeat conductance at tick {tick}"
            )

    return {
        "status": "pass",
        "graph": "six-cell toy CSR; cell 0 -> cell 1 (+20), cell 0 -> cell 2 (-20)",
        "dt_ms": DT_MS,
        "expected_delay_steps": DELAY_STEPS,
        "expected_refractory_steps": REFRACTORY_STEPS,
        "dense": dense_summary,
        "native": native_summary,
        "dense_refractory": dense_refractory,
        "native_refractory": native_refractory,
        "checks": ["signed conductance", "18-step delay", "22-step refractory bound", "incoming suppression during refractory", "dense/native parity", "fresh-instance deterministic replay"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source-root",
        default=".runtime/brain/source",
    )
    parser.add_argument("--native-library", default=None)
    args = parser.parse_args()
    result = run(args)
    import json

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
