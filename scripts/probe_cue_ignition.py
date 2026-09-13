"""Does a brief synthetic cue leave the full retained graph self-sustaining?

Diagnosis for the conditioning result: the candidate teacher neuron fired
without teaching current. Run in .runtime/brain/venv. No learning rule, body
or observer participates. Every run is new and retained.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import gc
import json
from pathlib import Path
import sys
import time
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.brain_probe import array_sha256, file_sha256, import_native_brain, write_json
from flybrain.conditioning import step_with_current
from scripts.run_conditioning_probe import cue_partition

CODE_CUE, CODE_TEACHER = 1, 2


def schedule(plan: dict, arm: dict) -> np.ndarray:
    """0=no input, bit 1=cue current, bit 2=teacher current; one entry per bin."""
    dt = plan["step_ms"]
    spans = [plan["prestimulus_ms"], plan["stimulus_ms"], plan["poststimulus_ms"],
             plan["teacher_pulse_ms"], plan["late_window_ms"], *plan["teacher_starts_after_onset_ms"]]
    if any(isinstance(t, bool) or not isinstance(t, int) or t < 0 or t % dt for t in spans):
        raise ValueError("All event boundaries must be nonnegative grid-aligned integers")
    pre, stim, post = (plan[k] // dt for k in ("prestimulus_ms", "stimulus_ms", "poststimulus_ms"))
    codes = np.zeros(pre + stim + post, dtype=np.int8)
    if arm["cue_cells"] > 0:
        codes[pre:pre + stim] |= CODE_CUE
    if arm["teacher_pulses"]:
        for start in plan["teacher_starts_after_onset_ms"]:
            lo = pre + start // dt
            hi = lo + plan["teacher_pulse_ms"] // dt
            if hi > pre + stim:
                raise ValueError("Teacher pulses must end inside the stimulus period")
            codes[lo:hi] |= CODE_TEACHER
    return codes


def windows(plan: dict) -> dict[str, tuple[int, int]]:
    dt = plan["step_ms"]
    pre, stim, post = (plan[k] // dt for k in ("prestimulus_ms", "stimulus_ms", "poststimulus_ms"))
    late = plan["late_window_ms"] // dt
    if post - late < 1000 // dt:
        raise ValueError("Late window must start at least 1000 ms after input ends")
    return {"pre": (0, pre), "stimulus": (pre, pre + stim),
            "post_early": (pre + stim, pre + stim + post - late),
            "post_late": (pre + stim + post - late, pre + stim + post)}


def summarize(counts_by_bin: np.ndarray, totals: np.ndarray, teacher_col: int, mbon_col: int,
              kc_cols: slice, window: tuple[int, int], dt: int) -> dict:
    lo, hi = window
    c = counts_by_bin[lo:hi]
    bins = hi - lo
    return {"bins": bins, "duration_ms": bins * dt,
            "graph_spikes": int(totals[lo:hi].sum()),
            "graph_spikes_per_bin": float(totals[lo:hi].mean()) if bins else 0.0,
            "teacher_spikes": int(c[:, teacher_col].sum()),
            "mbon_spikes": int(c[:, mbon_col].sum()),
            "eligible_kc_spikes": int(c[:, kc_cols].sum()),
            "eligible_kc_cells_ever_active": int((c[:, kc_cols].sum(0) > 0).sum())}


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["schema"] != "flybrain.cue_ignition_probe.v1" or plan["side"] != "L":
        raise ValueError("Unsupported plan")
    schedules = {arm["name"]: schedule(plan, arm) for arm in plan["conditions"]}
    if len(schedules) != len(plan["conditions"]):
        raise ValueError("Duplicate condition name")
    win = windows(plan)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    circuit = ROOT / plan["circuit_run"]
    manifest = json.loads((circuit / "manifest.json").read_text(encoding="utf-8"))
    if file_sha256(graph) != manifest["graph"]["sha256"]:
        raise ValueError("Graph differs from inspected anatomy")
    provenance_paths = [Path(__file__).resolve(), ROOT / "scripts/run_conditioning_probe.py",
                        ROOT / "flybrain/conditioning.py", plan_path, graph, dll,
                        source / "doom/native.py", source / "doom/engine.py", source / "doom/kernel.cpp",
                        circuit / "manifest.json"]
    provenance = {str(path.relative_to(ROOT)): file_sha256(path) for path in provenance_paths}
    write_json(output / "provenance.json", provenance)
    NativeBrain = import_native_brain(source, dll)
    brain = NativeBrain(graph)
    index = {int(root_id): i for i, root_id in enumerate(brain.ids)}
    mbon, teacher = index[plan["mbon_id"]], index[plan["teacher_id"]]
    with np.load(circuit / "eligible_edges.npz", allow_pickle=False) as saved:
        mask = saved["target_id"] == plan["mbon_id"]
        pres = np.asarray(saved["source_graph_index"][mask], dtype=np.int64)
    cues = cue_partition(pres, plan["cue_size"], plan["seed"])
    kc_pool = np.unique(pres)
    selected = np.concatenate((kc_pool, [teacher, mbon])).astype(np.int64)
    kc_cols, teacher_col, mbon_col = slice(0, len(kc_pool)), len(kc_pool), len(kc_pool) + 1
    superclass = np.asarray(brain.superclass).astype(str)
    n = brain.n
    del brain
    gc.collect()
    dt = plan["step_ms"]
    result = {"schema": "flybrain.cue_ignition_result.v1", "status": "running", "boundary": plan["boundary"],
              "sustained_definition": plan["sustained_definition"], "windows_ms": {k: [v[0] * dt, v[1] * dt] for k, v in win.items()},
              "cue_root_ids": {k: [int(x) for x in np.asarray(np.load(graph)["ids"])[v]] for k, v in cues.items()},
              "conditions": {}, "provenance": provenance}
    write_json(output / "run.json", result)
    started = time.perf_counter()
    for arm in plan["conditions"]:
        name = arm["name"]
        cue_nodes = cues[arm.get("cue", "A")][:arm["cue_cells"]]
        if len(cue_nodes) != arm["cue_cells"]:
            raise ValueError(f"{name}: cue partition too small")
        currents = np.zeros((4, n), dtype=np.float32)
        currents[CODE_CUE, cue_nodes] = arm["cue_current"]
        currents[CODE_TEACHER, teacher] = 30.0
        currents[CODE_CUE | CODE_TEACHER] = currents[CODE_CUE] + currents[CODE_TEACHER]
        codes = schedules[name]
        model = NativeBrain(graph)
        rows = len(codes)
        counts = np.zeros((rows, len(selected)), dtype=np.int32)
        totals = np.zeros(rows, dtype=np.int64)
        window_totals = {k: np.zeros(n, dtype=np.int64) for k in win}
        hashes = []
        wall = 0.0
        for row, code in enumerate(codes):
            observed, elapsed = step_with_current(model, currents[int(code)], dt)
            wall += elapsed
            counts[row] = observed[selected]
            totals[row] = observed.sum(dtype=np.int64)
            hashes.append(array_sha256(observed))
            for key, (lo, hi) in win.items():
                if lo <= row < hi:
                    window_totals[key] += observed
        path = output / f"{name}.npz"
        np.savez_compressed(path, input_codes=codes, selected_indices=selected, selected_counts=counts,
                            total_counts=totals, full_count_sha256=np.asarray(hashes),
                            cue_nodes=cue_nodes, currents_sha256=np.asarray([array_sha256(c) for c in currents]),
                            **{f"full_totals_{k}": v for k, v in window_totals.items()})
        summary = {"cue_cells": int(arm["cue_cells"]), "cue_current": float(arm["cue_current"]),
                   "teacher_pulses": bool(arm["teacher_pulses"]), "cue": arm.get("cue", "A"),
                   "file": str(path.relative_to(ROOT)), "sha256": file_sha256(path), "native_wall_seconds": wall,
                   "windows": {k: summarize(counts, totals, teacher_col, mbon_col, kc_cols, v, dt) for k, v in win.items()}}
        late = window_totals["post_late"]
        active_late = np.flatnonzero(late)
        classes, per_class = np.unique(superclass[active_late], return_counts=True)
        summary["sustained"] = bool(late.sum() > 0)
        summary["post_late_active_neurons"] = int(len(active_late))
        summary["post_late_active_by_superclass"] = {str(c): int(k) for c, k in zip(classes, per_class)}
        summary["stimulus_active_neurons"] = int((window_totals["stimulus"] > 0).sum())
        # First bin with zero whole-graph spikes after input ends, if any.
        after = np.flatnonzero(codes)[-1] + 1 if np.any(codes) else 0
        quiet = np.flatnonzero(totals[after:] == 0)
        summary["first_silent_bin_after_input_ms"] = int((after + quiet[0]) * dt) if len(quiet) else None
        result["conditions"][name] = summary
        write_json(output / "run.json", result)
        print(json.dumps({"condition": name, "sustained": summary["sustained"],
                          "late_graph_spikes_per_bin": summary["windows"]["post_late"]["graph_spikes_per_bin"],
                          "teacher_stim": summary["windows"]["stimulus"]["teacher_spikes"],
                          "teacher_late": summary["windows"]["post_late"]["teacher_spikes"],
                          "wall": round(wall, 1)}), flush=True)
        del model
        gc.collect()
    result["checks"] = {"sources_unchanged": all(file_sha256(ROOT / p) == c for p, c in provenance.items())}
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure",
                  wall_seconds=time.perf_counter() - started)
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "benchmarks/cue-ignition.json")
    args = parser.parse_args()
    output = ROOT / "outputs/cue-ignition" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output)}), flush=True)
    try:
        result = run(args.plan.resolve(), output)
    except Exception as error:
        if output.is_dir():
            write_json(output / "failure.json", {"error": repr(error)})
        raise
    print(json.dumps({"output": str(output), "status": result["status"]}), flush=True)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
