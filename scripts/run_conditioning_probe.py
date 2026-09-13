"""One frozen synthetic conditioning comparison in the full retained graph.

Run in .runtime/brain/venv. The production observer and body are untouched.
Every run is new; raw attempts, including null or failed runs, are retained.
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
from flybrain.conditioning import CandidateEligibilityPlasticity, step_with_current


def schedule(plan: dict, arm: dict) -> np.ndarray:
    """0=dark, 1=A only, 2=teacher only, 3=A and teacher."""
    dt = plan["step_ms"]
    if dt != 5 or plan["training_trials"] != 1:
        raise ValueError("This frozen probe supports one trial and 5 ms bins")
    times = [plan["training_duration_ms"], plan["cue_duration_ms"],
             plan["teacher_pulse_ms"], arm["cue_start_ms"], *arm["teacher_starts_ms"]]
    if any(isinstance(t, bool) or not isinstance(t, int) or t < 0 or t % dt for t in times):
        raise ValueError("All event boundaries must be nonnegative grid-aligned integers")
    result = np.zeros(plan["training_duration_ms"] // dt, dtype=np.int8)
    lo = arm["cue_start_ms"] // dt
    hi = lo + plan["cue_duration_ms"] // dt
    if hi > len(result):
        raise ValueError("Cue exceeds training duration")
    result[lo:hi] |= 1
    for start in arm["teacher_starts_ms"]:
        lo, hi = start // dt, (start + plan["teacher_pulse_ms"]) // dt
        if hi > len(result):
            raise ValueError("Teacher pulse exceeds training duration")
        result[lo:hi] |= 2
    return result


def cue_partition(pool: np.ndarray, size: int, seed: int) -> dict[str, np.ndarray]:
    pool = np.unique(pool)
    if size <= 0 or size % 2 or len(pool) < 2 * size + size // 2:
        raise ValueError("Need an even cue size and sufficient unique source cells")
    order = np.random.default_rng(seed).permutation(pool)
    return {"A": order[:size], "B": order[size:2 * size],
            "C": np.concatenate((order[:size // 2], order[2 * size:2 * size + size // 2]))}


def verify_current_parity(NativeBrain, graph, output):
    """Compare custom current stepping to the pinned encoder on this full graph."""
    reference, custom = NativeBrain(graph), NativeBrain(graph)
    retinal_frames = np.random.default_rng(1).random((12, len(reference.retina))).astype(np.float32)
    currents, hashes = [], []
    for frame in retinal_frames:
        expected, _ = reference.step(frame, 5.0, lamina_bias=12.0)
        # The encoder depends on its retinal history, not the ensuing spikes.
        supplied = reference.drive.copy()
        actual, _ = step_with_current(custom, supplied, 5.0)
        if not np.array_equal(actual, expected):
            raise AssertionError("Custom current stepping differs from native counts")
        currents.append(supplied)
        hashes.append(array_sha256(actual))
    names = ("v", "g", "refractory", "drive", "previous_drive", "queue", "queue_count",
             "counts", "active", "active_flag", "nactive", "last")
    state = {}
    for name in names:
        if not np.array_equal(getattr(reference, name), getattr(custom, name)):
            raise AssertionError(f"Custom current final state differs: {name}")
        state[name] = array_sha256(getattr(custom, name))
    if (reference.cursor, reference.sim_ms, reference.total_spikes) != (custom.cursor, custom.sim_ms, custom.total_spikes):
        raise AssertionError("Custom current clocks differ")
    if np.any(custom.luminance):
        raise AssertionError("Custom current unexpectedly changed the unused retinal filter")
    np.savez_compressed(output / "native-current-parity.npz", retinal_frames=retinal_frames,
                        currents=np.asarray(currents), count_sha256=np.asarray(hashes))
    report = {"pass": True, "neurons": custom.n, "simulated_ms": custom.sim_ms,
              "spikes": custom.total_spikes, "final_state_hashes": state,
              "boundary": "Retinal filter only advances in the reference encoder; the custom interface receives its exact currents. All subsequent state and counts agree.",
              "file_sha256": file_sha256(output / "native-current-parity.npz")}
    write_json(output / "native-current-parity.json", report)
    del reference, custom
    gc.collect()
    return report


def record_phase(brain, currents, input_codes, selected, mbon, teacher, output,
                 dt, plasticity=None, response_start=0):
    rows, cells = len(input_codes), len(selected)
    counts = np.zeros((rows, cells), dtype=np.int32)
    totals = np.zeros(rows, dtype=np.int64)
    full_totals = np.zeros(brain.n, dtype=np.int64)
    hashes = []
    weights, traces = [], []
    response = 0
    native_wall = 0.0
    for row, code in enumerate(input_codes):
        observed, elapsed = step_with_current(brain, currents[int(code)], dt)
        native_wall += elapsed
        # These are exact NativeBrain kernel counts, never supplied labels.
        counts[row] = observed[selected]
        totals[row] = observed.sum(dtype=np.int64)
        full_totals += observed
        hashes.append(array_sha256(observed))
        if row >= response_start:
            response += int(observed[mbon])
        if plasticity is not None:
            plasticity.update(observed, dt)
            weights.append(plasticity.current_weights.copy())
            traces.append(plasticity.trace.copy())
    arrays = dict(input_codes=input_codes, selected_indices=selected,
                  selected_counts=counts, total_counts=totals,
                  full_neuron_totals=full_totals, full_count_sha256=np.asarray(hashes),
                  bin_end_ms=np.arange(1, rows + 1, dtype=np.int64) * dt)
    if plasticity is not None:
        arrays.update(eligible_weights=np.asarray(weights), eligibility_trace=np.asarray(traces))
    np.savez_compressed(output, **arrays)
    teacher_slot = int(np.flatnonzero(selected == teacher)[0])
    return {"path": str(output.relative_to(ROOT)), "sha256": file_sha256(output),
            "mbon_response_spikes": response, "response_window_ms": (rows - response_start) * dt,
            "teacher_spikes": int(counts[:, teacher_slot].sum()),
            "full_graph_spikes": int(full_totals.sum()), "native_wall_seconds": native_wall,
            "simulated_ms": rows * dt, "full_counts_digest": array_sha256(np.asarray(hashes))}


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if (plan["schema"] != "flybrain.synthetic_conditioning_probe.v1" or
            plan["side"] != "L" or plan["mbon_id"] != 10704 or plan["teacher_id"] != 11900 or
            plan["eligibility_tau_ms"] != 500.0):
        raise ValueError("Unsupported frozen circuit or rule")
    schedules = {arm["name"]: schedule(plan, arm) for arm in plan["conditions"]}
    if len(schedules) != len(plan["conditions"]):
        raise ValueError("Duplicate condition name")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    circuit = ROOT / plan["circuit_run"]
    manifest = json.loads((circuit / "manifest.json").read_text(encoding="utf-8"))
    if file_sha256(graph) != manifest["graph"]["sha256"]:
        raise ValueError("Graph differs from inspected anatomy")
    for filename, checksum in manifest["files_sha256"].items():
        if file_sha256(circuit / filename) != checksum:
            raise ValueError(f"Circuit artifact checksum mismatch: {filename}")
    provenance_paths = [Path(__file__).resolve(), ROOT / "flybrain/conditioning.py", plan_path,
                        graph, dll, dll.with_suffix(".dll.json"), source / "doom/native.py",
                        source / "doom/engine.py", source / "doom/kernel.cpp", circuit / "manifest.json"]
    provenance = {str(path.relative_to(ROOT)): file_sha256(path) for path in provenance_paths}
    write_json(output / "provenance.json", provenance)
    NativeBrain = import_native_brain(source, dll)
    parity = verify_current_parity(NativeBrain, graph, output)
    brain = NativeBrain(graph)
    index = {int(root_id): i for i, root_id in enumerate(brain.ids)}
    mbon, teacher = index[plan["mbon_id"]], index[plan["teacher_id"]]
    with np.load(circuit / "eligible_edges.npz", allow_pickle=False) as saved:
        mask = saved["target_id"] == plan["mbon_id"]
        edges = np.asarray(saved["edge_index"][mask], dtype=np.int64)
        pres = np.asarray(saved["source_graph_index"][mask], dtype=np.int64)
        base = saved["weight"][mask].copy()
    sources = {row["source_graph_index"]: row["source"] for row in manifest["candidate_pool"]["sources"]}
    if (not len(edges) or len(np.unique(edges)) != len(edges) or
            any(sources[int(i)]["soma_side"] != "L" or not sources[int(i)]["type"].startswith("KCg") for i in pres) or
            np.any(brain.post[edges] != mbon) or np.any(base <= 0) or
            not np.array_equal(brain.weight[edges], base)):
        raise ValueError("Eligible mask fails positive, ipsilateral KCg-to-MBON checks")
    cues = cue_partition(pres, plan["cue_size"], plan["seed"])
    selected = np.concatenate((np.unique(pres), [teacher, mbon])).astype(np.int64)
    currents = np.zeros((6, brain.n), dtype=np.float32)
    currents[1, cues["A"]] = plan["cue_current"]
    currents[2, teacher] = plan["teacher_current"]
    currents[3] = currents[1] + currents[2]
    currents[4, cues["B"]] = plan["cue_current"]
    currents[5, cues["C"]] = plan["cue_current"]
    np.savez_compressed(output / "inputs.npz", currents=currents, eligible_edges=edges,
                        pre_indices=pres, base_weights=base, selected_ids=brain.ids[selected],
                        **{f"cue_{name}": nodes for name, nodes in cues.items()})
    input_manifest = {"selection_before_outcomes": True, "teacher_id": plan["teacher_id"],
                      "mbon_id": plan["mbon_id"], "eligible_edges": len(edges),
                      "currents_sha256": [array_sha256(x) for x in currents],
                      "inputs_file_sha256": file_sha256(output / "inputs.npz"),
                      "cue_root_ids": {k: brain.ids[v].tolist() for k, v in cues.items()},
                      "cue_base_weight_sums": {k: float(base[np.isin(pres, v)].sum()) for k, v in cues.items()}}
    write_json(output / "input-manifest.json", input_manifest)
    original_weights = brain.weight.copy()
    del brain
    gc.collect()
    dt = plan["step_ms"]
    warm = plan["test_prestimulus_ms"] // dt
    cue_bins = plan["cue_duration_ms"] // dt
    rest = plan["test_poststimulus_ms"] // dt
    test_schedules = {}
    for cue, code in (("A", 1), ("B", 4), ("C", 5)):
        codes = np.zeros(warm + cue_bins + rest, dtype=np.int8)
        codes[warm:warm + cue_bins] = code
        test_schedules[cue] = codes

    def test_cues(label, state_path=None):
        reports = {}
        for cue in plan["test_cues"]:
            model = NativeBrain(graph)
            if state_path is not None:
                restored = CandidateEligibilityPlasticity.import_state(model, state_path)
                restored.set_enabled(False)
                restored.trace.fill(0)
                del restored
            reports[cue] = record_phase(model, currents, test_schedules[cue], selected, mbon,
                                        teacher, output / f"{label}-test-{cue}.npz", dt,
                                        response_start=warm)
            del model
            gc.collect()
        return reports

    started = time.perf_counter()
    baseline = test_cues("baseline")
    result = {"schema": "flybrain.synthetic_conditioning_result.v1", "status": "running",
              "boundary": plan["boundary"], "baseline": baseline, "conditions": {},
              "input_manifest": input_manifest, "provenance": provenance, "native_current_parity": parity}
    write_json(output / "run.json", result)
    print(json.dumps({"phase": "baseline", "responses": {k: v["mbon_response_spikes"] for k, v in baseline.items()}}), flush=True)
    for arm in plan["conditions"]:
        name = arm["name"]
        model = NativeBrain(graph)
        rule = CandidateEligibilityPlasticity(model, edges, pres, teacher, eta=plan["eta"],
                                              minimum_fraction=plan["minimum_fraction"], enabled=arm["learning"])
        training = record_phase(model, currents, schedules[name], selected, mbon, teacher,
                                output / f"{name}-training.npz", dt, rule)
        changed = np.flatnonzero(model.weight != original_weights)
        untouched = bool(np.isin(changed, edges).all())
        if not untouched:
            raise AssertionError("Unexpected changes outside declared eligible weights")
        fractions = rule.current_weights / rule.base_weights
        state_path = rule.export_state(output / f"{name}-plastic-state.npz")
        summary = {"training": training, "changed_edge_count": len(changed),
                   "noneligible_weights_unchanged": untouched,
                   "minimum_fraction": float(fractions.min()), "mean_fraction": float(fractions.mean()),
                   "cue_weight_fractions": {k: float(fractions[np.isin(pres, v)].mean()) for k, v in cues.items()},
                   "state_file_sha256": file_sha256(state_path)}
        del rule, model
        gc.collect()
        summary["tests"] = test_cues(name, state_path)
        summary["mbon_spike_changes"] = {k: v["mbon_response_spikes"] - baseline[k]["mbon_response_spikes"]
                                         for k, v in summary["tests"].items()}
        result["conditions"][name] = summary
        write_json(output / "run.json", result)
        print(json.dumps({"phase": name, "changed_edges": len(changed),
                          "teacher_spikes": training["teacher_spikes"], "responses":
                          {k: v["mbon_response_spikes"] for k, v in summary["tests"].items()}}), flush=True)
    # A fresh baseline after all training is an independent parameter-reset control.
    result["weight_reset"] = test_cues("weight-reset")
    result["checks"] = {
        "frozen_weights_unchanged": result["conditions"]["frozen"]["changed_edge_count"] == 0,
        "frozen_full_counts_match_baseline": all(result["conditions"]["frozen"]["tests"][k]["full_counts_digest"] == baseline[k]["full_counts_digest"] for k in baseline),
        "weight_reset_full_counts_match_baseline": all(result["weight_reset"][k]["full_counts_digest"] == baseline[k]["full_counts_digest"] for k in baseline),
        "all_noneligible_weights_unchanged": all(v["noneligible_weights_unchanged"] for v in result["conditions"].values()),
        "sources_unchanged": all(file_sha256(ROOT / path) == checksum for path, checksum in provenance.items()),
    }
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure",
                  wall_seconds=time.perf_counter() - started)
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "benchmarks/conditioning-probe.json")
    args = parser.parse_args()
    output = ROOT / "outputs/conditioning-probe" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output)}), flush=True)
    try:
        result = run(args.plan.resolve(), output)
    except Exception as error:
        if output.is_dir():
            write_json(output / "failure.json", {"error": repr(error)})
        raise
    print(json.dumps({"output": str(output), "status": result["status"], "checks": result["checks"]}), flush=True)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
