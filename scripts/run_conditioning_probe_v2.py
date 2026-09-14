"""Odor conditioning on the declared calibrated brain.

Cues are measured-transduction odor pulses through the fly's own ORNs; the
teaching signal is a synthetic current in left PPL101; the plasticity rule and
eligible edge set are the ones from the first conditioning probe. Run in
.runtime/brain/venv. Every run is new; raw attempts are retained.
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
from flybrain.conditioning import CandidateEligibilityPlasticity
from flybrain.odor_world import ReceptorIndex, pulse_current_series
from flybrain.event_plasticity import MeasuredEventPlasticity
from flybrain.timing_plasticity import MeasuredTimingPlasticity, restore_weights
from scripts.probe_olfactory_route import background_currents, load_annotations


def trial_layout(plan: dict, arm: dict) -> dict:
    """Bin layout of one training trial: lead, odor, tail; teacher pulses relative to odor onset."""
    dt = plan["step_ms"]
    lead, onset, duration, tail = (plan[k] for k in ("trial_lead_ms", "odor_onset_ms", "odor_duration_ms", "trial_tail_ms"))
    if any(x % dt for x in (lead, onset, duration, tail, plan["teacher_pulse_ms"])):
        raise ValueError("all durations must be multiples of step_ms")
    total = lead + onset + duration + tail
    teacher = np.zeros(total // dt, dtype=bool)
    pulses = arm.get("teacher_pulses_ms")
    if pulses is None:
        pulses = [(start, plan["teacher_pulse_ms"]) for start in arm["teacher_starts_after_onset_ms"]]
    for start, length in pulses:
        if start % dt or length % dt or length <= 0:
            raise ValueError("teacher pulses must be grid aligned with positive length")
        lo = (lead + onset + start) // dt
        hi = lo + length // dt
        if lo < 0 or hi > len(teacher):
            raise ValueError("teacher pulse lies outside the trial")
        teacher[lo:hi] = True
    return {"bins": total // dt, "lead_bins": lead // dt, "teacher": teacher}


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["schema"] != "flybrain.odor_conditioning_probe.v1" or plan["side"] not in ("L", "R"):
        raise ValueError("Unsupported plan")
    config = load_configuration(ROOT / plan["brain_configuration"])
    layouts = {arm["name"]: trial_layout(plan, arm) for arm in plan["conditions"]}
    if len(layouts) != len(plan["conditions"]):
        raise ValueError("Duplicate condition name")
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    write_json(output / "brain-configuration.json", config)
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    circuit = ROOT / plan["circuit_run"]
    manifest = json.loads((circuit / "manifest.json").read_text(encoding="utf-8"))
    if file_sha256(graph) != manifest["graph"]["sha256"]:
        raise ValueError("Graph differs from inspected anatomy")
    provenance_paths = [Path(__file__).resolve(), ROOT / "flybrain/brain_configuration.py", ROOT / "flybrain/conditioning.py",
                        ROOT / "flybrain/damped.py", ROOT / "flybrain/native/kernel_damped.cpp", ROOT / "flybrain/odor_world.py",
                        ROOT / "scripts/probe_olfactory_route.py", plan_path, ROOT / plan["brain_configuration"], graph, dll,
                        circuit / "manifest.json"]
    provenance = {str(p.relative_to(ROOT)): file_sha256(p) for p in provenance_paths}
    write_json(output / "provenance.json", provenance)
    NativeBrain = import_native_brain(source, dll)
    receptors = ReceptorIndex.from_annotations(ROOT)
    probe = NativeBrain(graph)
    index = {int(r): i for i, r in enumerate(probe.ids)}
    mbon, teacher = index[plan["mbon_id"]], index[plan["teacher_id"]]
    with np.load(circuit / "eligible_edges.npz", allow_pickle=False) as saved:
        mask = saved["target_id"] == plan["mbon_id"]
        edges = np.asarray(saved["edge_index"][mask], dtype=np.int64)
        pres = np.asarray(saved["source_graph_index"][mask], dtype=np.int64)
        base = saved["weight"][mask].copy()
    if np.any(probe.post[edges] != mbon) or not np.array_equal(probe.weight[edges], base):
        raise ValueError("Eligible edges do not match the graph")
    n = int(probe.n)
    del probe
    gc.collect()
    dt = plan["step_ms"]
    cue_types = {"A": plan["cue_a"], "B": plan["cue_b"]}
    phases = [float(x) for x in plan.get("test_peak_rates_hz", [plan["peak_rate_hz"]])]
    if not phases or any(x <= 10 or x > 200 for x in phases):
        raise ValueError("test_peak_rates_hz must be within the source ORN range")
    series = {}
    for cue, orn_type in cue_types.items():
        for peak in sorted(set([float(plan["peak_rate_hz"])] + phases)):
            vectors, record = pulse_current_series(receptors, orn_type, float(plan["odor_onset_ms"]),
                                                   float(plan["odor_duration_ms"]), peak, float(dt),
                                                   tail_ms=float(plan["trial_tail_ms"]))
            series[(cue, peak)] = vectors
            if peak == float(plan["peak_rate_hz"]):
                write_json(output / f"cue-{cue}-series.json", {k: v for k, v in record.items() if not hasattr(v, "shape")})
    rule_name = plan.get("rule", "candidate_eligibility")
    if rule_name not in ("candidate_eligibility", "measured_timing", "measured_event"):
        raise ValueError("rule must be candidate_eligibility, measured_timing or measured_event")
    teacher_vector = np.zeros(n, dtype=np.float32)
    teacher_vector[teacher] = plan["teacher_current"]
    probe_ids = np.asarray(NativeBrain(graph).ids)
    types_all, _, classes_all = load_annotations(ROOT, probe_ids)
    background, background_record = background_currents(config, n, types_all, classes_all, receptors)
    zero = np.ascontiguousarray(background, dtype=np.float32)  # resting drive is present in every bin
    selected = np.concatenate((np.unique(pres), [teacher, mbon])).astype(np.int64)
    onset_bin = plan["odor_onset_ms"] // dt
    response_end = (plan["odor_onset_ms"] + plan["odor_duration_ms"] + 200) // dt

    def fresh_brain():
        model = NativeBrain(graph)
        damping, record = configure_brain(config, model, graph)
        return model, damping, record

    def run_trial(model, damping, cue, teacher_mask, lead_bins, plasticity, counts_out, totals_out, offset, phase=None):
        """One trial: lead (no input), then the odor series; teacher pulses per mask."""
        vectors = series[(cue, float(plan["peak_rate_hz"]) if phase is None else phase)]
        total = lead_bins + len(vectors)
        for row in range(total):
            drive = zero if row < lead_bins else vectors[row - lead_bins] + background
            if teacher_mask[row]:
                drive = drive + teacher_vector
            observed, _ = damping.step_with_current(np.ascontiguousarray(drive, dtype=np.float32), dt)
            counts_out[offset + row] = observed[selected]
            totals_out[offset + row] = observed.sum(dtype=np.int64)
            if plasticity is not None:
                plasticity.update(observed, dt)
        return total

    def test_cues(label, state_path=None):
        """Each cue at every declared onset phase on a fresh brain; per-phase values plus mean and SD."""
        reports = {}
        for cue in plan["test_cues"]:
            per_phase = []
            for phase in phases:
                model, damping, _ = fresh_brain()
                if state_path is not None:
                    if rule_name in ("measured_timing", "measured_event"):
                        restore_weights(model, state_path)
                    else:
                        restored = CandidateEligibilityPlasticity.import_state(model, state_path)
                        restored.set_enabled(False)
                        restored.trace.fill(0)
                        del restored
                rows = len(series[(cue, phase)])  # phase is a peak rate here
                counts = np.zeros((rows, len(selected)), dtype=np.int32)
                totals = np.zeros(rows, dtype=np.int64)
                mask = np.zeros(rows, dtype=bool)
                run_trial(model, damping, cue, mask, 0, None, counts, totals, 0, phase)
                lo, hi = onset_bin, response_end
                response = int(counts[lo:hi, -1].sum())
                path = output / f"{label}-test-{cue}-peak{phase:g}.npz"
                np.savez_compressed(path, selected_indices=selected, selected_counts=counts, total_counts=totals)
                per_phase.append({"peak_rate_hz": phase, "mbon_response_spikes": response, "teacher_spikes": int(counts[:, -2].sum()),
                                  "kc_active": int((counts[lo:hi, :-2].sum(0) > 0).sum()), "graph_spikes": int(totals.sum()),
                                  "file": str(path.relative_to(ROOT)), "sha256": file_sha256(path)})
                del model, damping
                gc.collect()
            values = np.array([x["mbon_response_spikes"] for x in per_phase], dtype=np.float64)
            reports[cue] = {"phases": per_phase, "mbon_response_spikes": float(values.mean()),
                            "mbon_response_sd": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
                            "kc_active": float(np.mean([x["kc_active"] for x in per_phase])),
                            "teacher_spikes": float(np.mean([x["teacher_spikes"] for x in per_phase])),
                            "sha256": "|".join(x["sha256"] for x in per_phase)}
        return reports

    started = time.perf_counter()
    baseline = test_cues("baseline")
    result = {"schema": "flybrain.odor_conditioning_result.v1", "status": "running", "boundary": plan["boundary"],
              "cue_types": cue_types, "rule": rule_name, "test_peak_rates_hz": phases, "eligible_edges": int(len(edges)),
              "background": background_record,
              "baseline": baseline, "conditions": {}, "provenance": provenance}
    write_json(output / "run.json", result)
    print(json.dumps({"phase": "baseline", "responses": {k: (round(v["mbon_response_spikes"], 1), round(v["mbon_response_sd"], 1)) for k, v in baseline.items()},
                      "kc": {k: v["kc_active"] for k, v in baseline.items()}}), flush=True)
    original = NativeBrain(graph).weight.copy()
    for arm in plan["conditions"]:
        name = arm["name"]
        layout = layouts[name]
        model, damping, config_record = fresh_brain()
        configured = model.weight.copy()
        if rule_name == "measured_event":
            rule = MeasuredEventPlasticity(model, edges, pres, teacher, event_threshold=float(plan["event_threshold"]),
                                           minimum_fraction=plan["minimum_fraction"], enabled=arm["learning"], bin_ms=float(dt))
        elif rule_name == "measured_timing":
            rule = MeasuredTimingPlasticity(model, edges, pres, teacher, minimum_fraction=plan["minimum_fraction"],
                                            enabled=arm["learning"], bin_ms=float(dt),
                                            teacher_tonic_hz=float(plan.get("teacher_tonic_hz", 0.0)))
        else:
            rule = CandidateEligibilityPlasticity(model, edges, pres, teacher, eta=plan["eta"],
                                                  minimum_fraction=plan["minimum_fraction"], enabled=arm["learning"])
        trials = plan["training_trials"]
        counts = np.zeros((trials * layout["bins"], len(selected)), dtype=np.int32)
        totals = np.zeros(trials * layout["bins"], dtype=np.int64)
        offset = 0
        for _ in range(trials):
            offset += run_trial(model, damping, arm["cue"], layout["teacher"], layout["lead_bins"], rule, counts, totals, offset)
        changed = np.flatnonzero(model.weight != configured)
        if not np.isin(changed, edges).all():
            raise AssertionError("Unexpected changes outside declared eligible weights")
        state_path = rule.export_state(output / f"{name}-plastic-state.npz")
        np.savez_compressed(output / f"{name}-training.npz", selected_indices=selected, selected_counts=counts,
                            total_counts=totals, teacher_mask=layout["teacher"])
        fractions = rule.current_weights / rule.base_weights
        summary = {"config": config_record, "rule": rule_name, "changed_edge_count": int(len(changed)),
                   "edges_above_1.1": int((fractions > 1.1).sum()), "max_fraction": float(fractions.max()),
                   "teacher_spikes_training": int(counts[:, -2].sum()),
                   "teacher_spikes_in_pulses": int(counts[np.tile(layout["teacher"], trials), -2].sum()),
                   "kc_active_training": int((counts[:, :-2].sum(0) > 0).sum()),
                   "minimum_fraction": float(fractions.min()), "mean_fraction": float(fractions.mean()),
                   "edges_below_0.9": int((fractions < 0.9).sum()), "graph_spikes_training": int(totals.sum())}
        del rule, model, damping
        gc.collect()
        summary["tests"] = test_cues(name, state_path)
        summary["mbon_spike_changes"] = {k: v["mbon_response_spikes"] - baseline[k]["mbon_response_spikes"] for k, v in summary["tests"].items()}
        result["conditions"][name] = summary
        write_json(output / "run.json", result)
        print(json.dumps({"phase": name, "changed": summary["changed_edge_count"], "below0.9": summary["edges_below_0.9"],
                          "above1.1": summary["edges_above_1.1"], "teacher": summary["teacher_spikes_training"],
                          "responses": {k: (round(v["mbon_response_spikes"], 1), round(v["mbon_response_sd"], 1)) for k, v in summary["tests"].items()}}), flush=True)
    result["weight_reset"] = test_cues("weight-reset")
    result["checks"] = {
        "frozen_weights_unchanged": result["conditions"]["frozen"]["changed_edge_count"] == 0,
        "frozen_tests_match_baseline": all(result["conditions"]["frozen"]["tests"][k]["sha256"] == baseline[k]["sha256"] for k in baseline),
        "weight_reset_matches_baseline": all(result["weight_reset"][k]["sha256"] == baseline[k]["sha256"] for k in baseline),
        "sources_unchanged": all(file_sha256(ROOT / p) == c for p, c in provenance.items()),
    }
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure", wall_seconds=time.perf_counter() - started)
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "benchmarks/conditioning-probe-v2.json")
    args = parser.parse_args()
    output = ROOT / "outputs/conditioning-probe-v2" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output)}), flush=True)
    try:
        result = run(args.plan.resolve(), output)
    except Exception as error:
        if output.is_dir():
            write_json(output / "failure.json", {"error": repr(error)})
        raise
    print(json.dumps({"status": result["status"], "checks": result["checks"]}), flush=True)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
