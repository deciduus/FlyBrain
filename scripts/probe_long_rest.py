"""Long resting run of a declared brain configuration.

The olfactory screens check rest over 0.5 to 1.5 s windows. The conditioning
probe holds the brain at rest for 7 s per trial, and there the teacher cell
(PPL101) and MBON11 moved between states. This probe holds the configured
brain at rest with the declared spontaneous ORN drive for a declared duration
and reports class rates per 500 ms window. Run in .runtime/brain/venv.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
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
from flybrain.brain_probe import file_sha256, import_native_brain, write_json
from flybrain.odor_world import ReceptorIndex, pulse_current_series
from flybrain.shared_graph import load_shared_graph, lower_process_priority, make_brain
from flybrain.timing_plasticity import restore_weights
from scripts.probe_olfactory_route import background_currents, load_annotations
try:
    from flybrain.runlog import log as _rlog
except Exception:
    def _rlog(*a, **k): pass


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    config = load_configuration(ROOT / plan["brain_configuration"])
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    NativeBrain = import_native_brain(source, dll)
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    provenance = {str(p.relative_to(ROOT)): file_sha256(p) for p in
                  (Path(__file__).resolve(), ROOT / "flybrain/brain_configuration.py", ROOT / "flybrain/damped.py",
                   ROOT / "flybrain/native/kernel_damped.cpp", plan_path, ROOT / plan["brain_configuration"], graph, dll)}
    lower_process_priority()
    model = make_brain(NativeBrain, load_shared_graph(graph))  # memory-mapped read-only graph, private weights
    damping, config_record = configure_brain(config, model, graph)
    ids = np.asarray(model.ids)
    types, sides, classes = load_annotations(ROOT, ids)
    receptors = ReceptorIndex.from_annotations(ROOT)
    background, background_record = background_currents(config, int(model.n), types, classes, receptors)
    drive = np.ascontiguousarray(background, dtype=np.float32)
    dt = float(plan["step_ms"])
    if plan.get("restore_weights") is not None:
        restore_weights(model, ROOT / plan["restore_weights"])  # potentiated KC-to-MBON weights from a conditioning arm
    odor = None
    if plan.get("odor") is not None:
        o = plan["odor"]
        vectors, _ = pulse_current_series(receptors, o["orn_type"], float(o["onset_ms"]), float(o["duration_ms"]),
                                          float(o["peak_rate_hz"]), dt, tail_ms=0.0)
        odor = (int(o["start_ms"] // dt), vectors)  # bins from run start at which the series begins
    window = int(plan["window_ms"] // dt)
    windows = int(plan["duration_ms"] // plan["window_ms"])
    groups = {name: np.flatnonzero(classes == name) for name in plan["classes"]}
    groups.update({name: np.flatnonzero(types == name) for name in plan["types"]})
    groups["all"] = np.arange(int(model.n))
    readout = {(name, side): np.flatnonzero((types == name) & (sides == side)) for name, side in plan.get("readout_cells", [])}
    per_window = {name: [] for name in groups}
    per_cell = {f"{name}_{side}": [] for name, side in plan.get("readout_cells", [])}
    started = time.perf_counter()
    all_counts = np.zeros((windows, int(model.n)), dtype=np.int32)  # every cell, every window
    readout_index = np.concatenate([cells for cells in readout.values()]) if readout else np.zeros(0, dtype=np.int64)
    readout_bins = np.zeros((windows * window, len(readout_index)), dtype=np.int32)  # readout cells, every bin
    for w in range(windows):
        acc = np.zeros(int(model.n), dtype=np.int64)
        for b in range(window):
            step_drive = drive
            if odor is not None:
                row = w * window + b - odor[0]
                if 0 <= row < len(odor[1]):
                    step_drive = np.ascontiguousarray(odor[1][row] + background, dtype=np.float32)
            observed, _ = damping.step_with_current(step_drive, dt)
            acc += observed
            if len(readout_index):
                readout_bins[w * window + b] = observed[readout_index]
        seconds = plan["window_ms"] / 1000.0
        all_counts[w] = acc
        for name, cells in groups.items():
            per_window[name].append(float(acc[cells].mean() / seconds) if len(cells) else 0.0)
        for name, side in plan.get("readout_cells", []):
            cells = readout[(name, side)]
            per_cell[f"{name}_{side}"].append(float(acc[cells].mean() / seconds) if len(cells) else 0.0)
        line = {"window": w, "t_s": round((w + 1) * seconds, 2)}
        line.update({k: round(v[-1], 1) for k, v in per_window.items()})
        line.update({k: round(v[-1], 1) for k, v in per_cell.items()})
        if w % 4 == 0: _rlog(f"rest {round((w+1)*seconds,1)}s", kind="brain", KC=line.get("Kenyon_Cell"), PPL=line.get("PPL101"), all=line.get("all"))
        print(json.dumps(line), flush=True)
    result = {"schema": "flybrain.long_rest.v1", "plan": str(plan_path.relative_to(ROOT)), "config": config_record,
              "background": background_record, "rates_hz_per_window": per_window, "readout_hz_per_window": per_cell,
              "window_ms": plan["window_ms"], "duration_ms": plan["duration_ms"], "provenance": provenance,
              "wall_seconds": time.perf_counter() - started, "status": "complete"}
    np.savez_compressed(output / "counts.npz", window_counts=all_counts, readout_index=readout_index, readout_bins=readout_bins,
                        readout_names=np.array([f"{n}_{s}" for (n, s), cells in readout.items() for _ in cells]))
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args()
    output = ROOT / "outputs/long-rest" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output)}), flush=True)
    result = run(args.plan.resolve(), output)
    print(json.dumps({"status": result["status"], "wall_seconds": round(result["wall_seconds"])}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
