"""Drive labellar sugar and bitter gustatory receptor neurons and read proboscis motor neuron MN9.

Validation target: Shiu et al. 2024 (doi:10.1038/s41586-024-07763-9). Plan in
benchmarks/taste-route.json. Runs the declared calibrated brain configuration and the
uncalibrated source model side by side. Run in .runtime/brain/venv. No learning rule,
body or observer participates. Every run is new and retained under outputs/taste-route/.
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

from flybrain.brain_configuration import configure_brain, load_configuration
from flybrain.brain_probe import array_sha256, file_sha256, import_native_brain, write_json
from flybrain.conditioning import step_with_current
from flybrain.odor_world import current_for_rate, rate_for_current
from scripts.probe_cue_ignition import windows
from scripts.probe_olfactory_route import schedule


def load_frame(root: Path, ids: np.ndarray):
    import pyarrow.feather as feather
    frame = feather.read_table(root / ".runtime/brain/data/annotations.feather").to_pandas()
    return frame.set_index("bodyId").reindex(ids)


def select_grns(frame, rule: dict, key: str) -> tuple[np.ndarray, dict]:
    """Rule, not a list: class, subclass and type from the plan; side from the plan's side column."""
    spec = rule[key]
    cls = frame["class"].fillna("").astype(str).to_numpy()
    sub = frame["subclass"].fillna("").astype(str).to_numpy()
    typ = frame["type"].fillna("").astype(str).to_numpy()
    side = frame[rule["side_column"]].fillna("").astype(str).to_numpy()
    mask = (cls == spec["class"]) & (sub == spec["subclass"]) & np.isin(typ, spec["types"])
    per_side = {s: int((mask & (side == s)).sum()) for s in ("L", "R")}
    chosen = np.flatnonzero(mask & (side == rule["side"]))
    per_type = {t: int((mask & (side == rule["side"]) & (typ == t)).sum()) for t in spec["types"]}
    return chosen.astype(np.int64), {"cells_per_side_all": per_side, "driven_per_type": per_type,
                                     "driven_side": rule["side"], "driven_cells": int(len(chosen))}


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["schema"] != "flybrain.taste_route_probe.v1":
        raise ValueError("Unsupported plan")
    config = load_configuration(ROOT / plan["brain_configuration"])
    win = windows(plan)
    dt = plan["step_ms"]
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    write_json(output / "brain_configuration.json", config)
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    annotations = ROOT / ".runtime/brain/data/annotations.feather"
    provenance_paths = [Path(__file__).resolve(), ROOT / "flybrain/brain_configuration.py", ROOT / "flybrain/conditioning.py",
                        ROOT / "flybrain/damped.py", ROOT / "flybrain/odor_world.py", ROOT / "flybrain/native/kernel_damped.cpp",
                        ROOT / "scripts/probe_olfactory_route.py", ROOT / "scripts/probe_cue_ignition.py",
                        plan_path, ROOT / plan["brain_configuration"], graph, dll, annotations,
                        source / "doom/native.py", source / "doom/engine.py", source / "doom/kernel.cpp"]
    provenance = {str(path.relative_to(ROOT)): file_sha256(path) for path in provenance_paths}
    write_json(output / "provenance.json", provenance)
    NativeBrain = import_native_brain(source, dll)
    brain = NativeBrain(graph)
    ids = np.asarray(brain.ids)
    n = int(brain.n)
    superclass = np.asarray(brain.superclass).astype(str)
    del brain
    gc.collect()
    frame = load_frame(ROOT, ids)
    rule = plan["grn_selection_rule"]
    sets = {}
    selection = {}
    for key in ("sugar", "bitter"):
        cells, record = select_grns(frame, rule, key)
        if not len(cells):
            raise ValueError(f"{key} rule selected no cells")
        sets[key] = cells
        selection[key] = record
    if np.intersect1d(sets["sugar"], sets["bitter"]).size:
        raise ValueError("sugar and bitter sets overlap")
    types = frame["type"].fillna("").astype(str).to_numpy()
    sides = frame[plan["readout_side_column"]].fillna("").astype(str).to_numpy()
    readouts = {}
    for name in plan["readout_types"]:
        for index in np.flatnonzero(types == name):
            readouts[f"{name}_{sides[index] or 'unknown'}"] = int(index)
    if len(readouts) != 2 * len(plan["readout_types"]):
        raise ValueError("Expected one left and one right cell per readout type")
    selected = np.asarray(list(readouts.values()), dtype=np.int64)
    readout_cols = {name: i for i, name in enumerate(readouts)}
    rates = [float(r) for r in plan["target_rates_hz"]]
    currents = {r: float(current_for_rate(r)) for r in rates}
    conditions = [{"name": "silence", "drive": {}}]
    for key in ("sugar", "bitter"):
        conditions += [{"name": f"{key}_{r:g}hz", "drive": {key: r}} for r in rates]
    conditions.append({"name": "sugar_100hz+bitter_100hz", "drive": {"sugar": 100.0, "bitter": 100.0}})
    result = {"schema": "flybrain.taste_route_result.v1", "status": "running", "boundary": plan["boundary"],
              "question": plan["question"], "grn_selection_rule": rule, "selection": selection,
              "readouts": {k: int(ids[v]) for k, v in readouts.items()},
              "windows_ms": {k: [v[0] * dt, v[1] * dt] for k, v in win.items()},
              "currents_by_rate": {f"{r:g}": {"current": c, "isolated_rate_hz": float(rate_for_current(c))} for r, c in currents.items()},
              "neurons_total": n, "models": {}, "provenance": provenance}
    write_json(output / "run.json", result)
    started = time.perf_counter()
    for model_name in plan["models"]:
        result["models"][model_name] = {"configuration": None, "conditions": {}}
        for arm in conditions:
            name = arm["name"]
            drive = np.zeros(n, dtype=np.float32)
            driven = np.zeros(0, dtype=np.int64)
            for key, rate in arm["drive"].items():
                drive[sets[key]] = np.float32(currents[rate])
                driven = np.concatenate((driven, sets[key]))
            stimulated = bool(arm["drive"])
            codes = schedule(plan, stimulated)
            model = NativeBrain(graph)
            damping = None
            if model_name == "calibrated":
                damping, record = configure_brain(config, model, graph)
                result["models"][model_name]["configuration"] = record
            elif model_name != "native":
                raise ValueError("models must be 'calibrated' or 'native'")
            zero = np.zeros(n, dtype=np.float32)
            rows = len(codes)
            counts = np.zeros((rows, len(selected)), dtype=np.int32)
            totals = np.zeros(rows, dtype=np.int64)
            window_totals = {k: np.zeros(n, dtype=np.int64) for k in win}
            hashes = []
            wall = 0.0
            for row, code in enumerate(codes):
                current = drive if code else zero
                if damping is None:
                    observed, elapsed = step_with_current(model, current, dt)
                else:
                    observed, elapsed = damping.step_with_current(current, dt)
                wall += elapsed
                counts[row] = observed[selected]
                totals[row] = observed.sum(dtype=np.int64)
                hashes.append(array_sha256(observed))
                for key, (lo, hi) in win.items():
                    if lo <= row < hi:
                        window_totals[key] += observed
            path = output / f"{model_name}__{name}.npz"
            np.savez_compressed(path, input_codes=codes, selected_indices=selected, selected_counts=counts,
                                total_counts=totals, full_count_sha256=np.asarray(hashes), driven_cells=driven,
                                **{f"full_totals_{k}": v for k, v in window_totals.items()})
            not_driven = np.ones(n, dtype=bool)
            not_driven[driven] = False
            summary = {"drive": {k: {"rate_hz": v, "current": currents[v], "cells": int(len(sets[k]))} for k, v in arm["drive"].items()},
                       "driven_cells": int(len(driven)), "file": str(path.relative_to(ROOT)), "sha256": file_sha256(path),
                       "native_wall_seconds": wall, "windows": {}}
            for key, (lo, hi) in win.items():
                c = counts[lo:hi]
                wt = window_totals[key]
                summary["windows"][key] = {
                    "duration_ms": (hi - lo) * dt, "graph_spikes": int(totals[lo:hi].sum()),
                    "active_neurons": int((wt > 0).sum()),
                    "activated_excluding_driven": int(((wt > 0) & not_driven).sum()),
                    "driven_spikes": int(wt[driven].sum()) if len(driven) else 0,
                    "driven_mean_rate_hz": float(wt[driven].mean() * 1000.0 / ((hi - lo) * dt)) if len(driven) else 0.0,
                    "readout_spikes": {r: int(c[:, col].sum()) for r, col in readout_cols.items()}}
            stim = window_totals["stimulus"]
            active = np.flatnonzero((stim > 0) & not_driven)
            cls, per = np.unique(superclass[active], return_counts=True)
            summary["activated_by_superclass"] = {str(k): int(v) for k, v in zip(cls, per)}
            top = active[np.argsort(stim[active])[::-1][:25]]
            summary["top_activated"] = [{"bodyId": int(ids[i]), "type": types[i], "spikes": int(stim[i])} for i in top]
            late = window_totals["post_late"]
            summary["sustained"] = bool(late.sum() > 0)
            cls, per = np.unique(superclass[np.flatnonzero(late)], return_counts=True)
            summary["post_late_active_by_superclass"] = {str(k): int(v) for k, v in zip(cls, per)}
            result["models"][model_name]["conditions"][name] = summary
            write_json(output / "run.json", result)
            s = summary["windows"]["stimulus"]
            print(json.dumps({"model": model_name, "condition": name, "driven": summary["driven_cells"],
                              "driven_rate": round(s["driven_mean_rate_hz"], 1), "activated": s["activated_excluding_driven"],
                              "mn9": s["readout_spikes"], "sustained": summary["sustained"], "wall": round(wall, 1)}), flush=True)
            del model, damping
            gc.collect()
    result["checks"] = {"sources_unchanged": all(file_sha256(ROOT / p) == c for p, c in provenance.items())}
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure",
                  wall_seconds=time.perf_counter() - started)
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "benchmarks/taste-route.json")
    args = parser.parse_args()
    output = ROOT / "outputs/taste-route" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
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
