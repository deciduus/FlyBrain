"""Odor conditioning probe, process-parallel.

Same protocol, same numbers as scripts/run_conditioning_probe_v2.py: every
training arm and every cue test is a fresh brain, so they are independent jobs.
This driver runs them across worker processes. Each worker memory-maps the
shared derived graph once (flybrain.shared_graph) and builds every fresh brain
from it, applying the plan's cached index sets (flybrain.brain_configuration);
only the mutable weight vector and the state are private per brain, so a worker
holds about PER_WORKER_BYTES and the default worker count is cpu_count - 2
capped by available memory. Workers run below normal priority. Output layout and
run.json shape match the serial script so the findings tooling reads both. Run
in .runtime/brain/venv.
"""
from __future__ import annotations

import argparse
import faulthandler
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from datetime import UTC, datetime
import gc
import json
import os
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
from flybrain.conditioning import CandidateEligibilityPlasticity
from flybrain.odor_world import ReceptorIndex, pulse_current_sparse
from flybrain.shared_graph import default_workers, load_shared_graph, lower_process_priority, make_brain
from flybrain.event_plasticity import MeasuredEventPlasticity
from flybrain.timing_plasticity import MeasuredTimingPlasticity, restore_weights
from scripts.probe_olfactory_route import background_currents, load_annotations
from scripts.run_conditioning_probe_v2 import trial_layout
try:
    from flybrain.runlog import log as _rlog
except Exception:
    def _rlog(*a, **k): pass


def _teacher_mask(plan: dict, pulses, total_bins: int) -> "np.ndarray":
    dt = plan["step_ms"]; lead = plan["trial_lead_ms"]; onset = plan["odor_onset_ms"]
    mask = np.zeros(total_bins, dtype=bool)
    for start, length in pulses:
        if start % dt or length % dt or length <= 0:
            raise ValueError("teacher pulses must be grid aligned with positive length")
        lo = (lead + onset + start) // dt; hi = lo + length // dt
        if lo < 0 or hi > total_bins:
            raise ValueError("teacher pulse lies outside the trial")
        mask[lo:hi] = True
    return mask


def build_trials(plan: dict, arm: dict) -> list:
    """List of (teacher_mask, lead_bins, bins, odor_on) trials. Standard arms repeat one layout
    training_trials times (odor on). An arm with trial_sequence gets one entry per declared trial."""
    dt = plan["step_ms"]
    bins = (plan["trial_lead_ms"] + plan["odor_onset_ms"] + plan["odor_duration_ms"] + plan["trial_tail_ms"]) // dt
    lead_bins = plan["trial_lead_ms"] // dt
    seq = arm.get("trial_sequence")
    if seq is None:
        lay = trial_layout(plan, arm)
        return [(lay["teacher"], lead_bins, bins, True) for _ in range(plan["training_trials"])]
    trials = []
    for entry in seq:
        mask = _teacher_mask(plan, entry.get("teacher_pulses_ms", []), bins)
        trials.append((mask, lead_bins, bins, bool(entry.get("odor", True))))
    return trials

_CTX = None
_USE_GPU = False
PER_WORKER_BYTES = 800_000_000  # measured: ~605 MB steady, ~936 MB peak RSS (~0.70 GB private USS) per worker (docs/findings/2026-09-14-memory-diet.md)


def _worker_init(counter=None, gpu_workers=0):
    """The first gpu_workers workers to start take the OpenCL kernel (bit-exact with the CPU kernel,
    tests/test_damped_gpu_parity.py); the rest use the CPU kernel."""
    global _USE_GPU
    faulthandler.enable(file=sys.stderr, all_threads=True)
    lower_process_priority()
    if counter is not None and gpu_workers > 0:
        with counter.get_lock():
            rank = counter.value
            counter.value += 1
        _USE_GPU = rank < gpu_workers


def context(plan_path: Path, output: Path) -> dict:
    """Per-process state: the graph-backed objects the serial script builds once in run()."""
    global _CTX
    if _CTX is not None and _CTX["output"] == output:
        return _CTX
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    config = load_configuration(ROOT / plan["brain_configuration"])
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    NativeBrain = import_native_brain(source, dll)
    receptors = ReceptorIndex.from_annotations(ROOT)
    shared = load_shared_graph(graph)  # memory-mapped read-only arrays, one page-cache copy for every worker
    index = {int(r): i for i, r in enumerate(shared.ids)}
    mbon, teacher = index[plan["mbon_id"]], index[plan["teacher_id"]]
    circuit = ROOT / plan["circuit_run"]
    with np.load(circuit / "eligible_edges.npz", allow_pickle=False) as saved:
        mask = saved["target_id"] == plan["mbon_id"]
        edges = np.asarray(saved["edge_index"][mask], dtype=np.int64)
        pres = np.asarray(saved["source_graph_index"][mask], dtype=np.int64)
        base = saved["weight"][mask].copy()
    if np.any(shared.post[edges] != mbon) or not np.array_equal(shared.weight[edges], base):
        raise ValueError("Eligible edges do not match the graph")
    n = int(shared.n)
    probe_ids = np.asarray(shared.ids)
    dt = plan["step_ms"]
    cue_types = {"A": plan["cue_a"], "B": plan["cue_b"]}
    phases = [float(x) for x in plan.get("test_peak_rates_hz", [plan["peak_rate_hz"]])]
    teacher_vector = np.zeros(n, dtype=np.float32)
    teacher_vector[teacher] = plan["teacher_current"]
    types_all, _, classes_all = load_annotations(ROOT, probe_ids)
    background, background_record = background_currents(config, n, types_all, classes_all, receptors)
    zero = np.ascontiguousarray(background, dtype=np.float32)
    selected = np.concatenate((np.unique(pres), [teacher, mbon])).astype(np.int64)
    _CTX = dict(output=output, plan=plan, config=config, graph=graph, shared=shared, NativeBrain=NativeBrain, mbon=mbon, teacher=teacher,
                edges=edges, pres=pres, base=base, n=n, dt=dt, receptors=receptors, teacher_vector=teacher_vector,
                background=background, background_record=background_record, zero=zero, selected=selected,
                onset_bin=plan["odor_onset_ms"] // dt, response_end=(plan["odor_onset_ms"] + plan["odor_duration_ms"] + 200) // dt,
                phases=phases, cue_types=cue_types, rule_name=plan.get("rule", "candidate_eligibility"))
    return _CTX


def fresh_brain(c):
    model = make_brain(c["NativeBrain"], c["shared"])  # private weight copy over the shared graph
    if _USE_GPU:
        from flybrain.damped_gpu import DampingGPU
        damping, record = configure_brain(c["config"], model, c["graph"], damping_class=DampingGPU)
        record["kernel"] = "opencl"
    else:
        damping, record = configure_brain(c["config"], model, c["graph"])
        record["kernel"] = "cpu"
    return model, damping, record


def series_job(plan_path: Path, cue: str, peak: float) -> tuple[np.ndarray, np.ndarray, dict]:
    """The odor pulse of one cue at one peak rate in sparse form (driven cells, one float32 per bin), plus its record."""
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    receptors = ReceptorIndex.from_annotations(ROOT)
    orn_type = {"A": plan["cue_a"], "B": plan["cue_b"]}[cue]
    return pulse_current_sparse(receptors, orn_type, float(plan["odor_onset_ms"]), float(plan["odor_duration_ms"]),
                                float(peak), float(plan["step_ms"]), tail_ms=float(plan["trial_tail_ms"]))


def odor_drive(c, series, row: int) -> np.ndarray:
    """Bin ``row`` of a sparse series over the background: the same float32 sum as (dense row + background)."""
    indices, values = series[0], series[1]
    drive = c["background"].copy()
    drive[indices] = values[row] + c["background"][indices]
    return drive


def run_trial(c, model, damping, series, teacher_mask, lead_bins, plasticity, counts_out, totals_out, offset, odor_on=True):
    dt = c["dt"]
    total = lead_bins + len(series[1])
    for row in range(total):
        drive = c["zero"] if (row < lead_bins or not odor_on) else odor_drive(c, series, row - lead_bins)
        if teacher_mask[row]:
            drive = drive + c["teacher_vector"]
        observed, _ = damping.step_with_current(np.ascontiguousarray(drive, dtype=np.float32), dt)
        counts_out[offset + row] = observed[c["selected"]]
        totals_out[offset + row] = observed.sum(dtype=np.int64)
        if plasticity is not None:
            plasticity.update(observed, dt)
    return total


def test_job(plan_path: Path, output: Path, label: str, cue: str, phase: float, state_name: str | None, series) -> dict:
    """One cue test on a fresh brain: identical to one inner iteration of the serial test_cues.

    ``series`` is the sparse odor pulse of (cue, phase) from series_job."""
    c = context(plan_path, output)
    model, damping, _ = fresh_brain(c)
    if state_name is not None:
        state_path = output / f"{state_name}-plastic-state.npz"
        if c["rule_name"] in ("measured_timing", "measured_event"):
            restore_weights(model, state_path)
        else:
            restored = CandidateEligibilityPlasticity.import_state(model, state_path)
            restored.set_enabled(False)
            restored.trace.fill(0)
            del restored
    rows = len(series[1])
    selected = c["selected"]
    counts = np.zeros((rows, len(selected)), dtype=np.int32)
    totals = np.zeros(rows, dtype=np.int64)
    run_trial(c, model, damping, series, np.zeros(rows, dtype=bool), 0, None, counts, totals, 0)
    lo, hi = c["onset_bin"], c["response_end"]
    path = output / f"{label}-test-{cue}-peak{phase:g}.npz"
    np.savez_compressed(path, selected_indices=selected, selected_counts=counts, total_counts=totals)
    del model, damping
    gc.collect()
    return {"peak_rate_hz": phase, "mbon_response_spikes": int(counts[lo:hi, -1].sum()), "teacher_spikes": int(counts[:, -2].sum()),
            "kc_active": int((counts[lo:hi, :-2].sum(0) > 0).sum()), "graph_spikes": int(totals.sum()),
            "file": str(path.relative_to(ROOT)), "sha256": file_sha256(path)}


def train_job(plan_path: Path, output: Path, name: str, series) -> dict:
    """One training arm: identical to the serial per-arm block up to and excluding its tests.

    ``series`` is the sparse odor pulse of the arm's cue at the plan's peak rate."""
    c = context(plan_path, output)
    plan = c["plan"]
    arm = next(a for a in plan["conditions"] if a["name"] == name)
    model, damping, config_record = fresh_brain(c)
    configured = model.weight.copy()
    if c["rule_name"] == "measured_event":
        rule = MeasuredEventPlasticity(model, c["edges"], c["pres"], c["teacher"], event_threshold=float(plan["event_threshold"]),
                                       minimum_fraction=plan["minimum_fraction"], enabled=arm["learning"], bin_ms=float(c["dt"]))
    elif c["rule_name"] == "measured_timing":
        rule = MeasuredTimingPlasticity(model, c["edges"], c["pres"], c["teacher"], minimum_fraction=plan["minimum_fraction"],
                                        enabled=arm["learning"], bin_ms=float(c["dt"]),
                                        teacher_tonic_hz=float(plan.get("teacher_tonic_hz", 0.0)))
    else:
        rule = CandidateEligibilityPlasticity(model, c["edges"], c["pres"], c["teacher"], eta=plan["eta"],
                                              minimum_fraction=plan["minimum_fraction"], enabled=arm["learning"])
    trials = build_trials(plan, arm)
    selected = c["selected"]
    total_bins = sum(t[2] for t in trials)
    counts = np.zeros((total_bins, len(selected)), dtype=np.int32)
    totals = np.zeros(total_bins, dtype=np.int64)
    offset = 0
    for mask, lead_bins, _bins, odor_on in trials:
        offset += run_trial(c, model, damping, series, mask, lead_bins, rule, counts, totals, offset, odor_on=odor_on)
    changed = np.flatnonzero(model.weight != configured)
    if not np.isin(changed, c["edges"]).all():
        raise AssertionError("Unexpected changes outside declared eligible weights")
    rule.export_state(output / f"{name}-plastic-state.npz")
    np.savez_compressed(output / f"{name}-training.npz", selected_indices=selected, selected_counts=counts,
                        total_counts=totals, teacher_mask=np.concatenate([t[0] for t in trials]))
    fractions = rule.current_weights / rule.base_weights
    summary = {"config": config_record, "rule": c["rule_name"], "changed_edge_count": int(len(changed)),
               "edges_above_1.1": int((fractions > 1.1).sum()), "max_fraction": float(fractions.max()),
               "teacher_spikes_training": int(counts[:, -2].sum()),
               "teacher_spikes_in_pulses": int(counts[np.concatenate([t[0] for t in trials]), -2].sum()),
               "kc_active_training": int((counts[:, :-2].sum(0) > 0).sum()),
               "minimum_fraction": float(fractions.min()), "mean_fraction": float(fractions.mean()),
               "edges_below_0.9": int((fractions < 0.9).sum()), "graph_spikes_training": int(totals.sum())}
    del rule, model, damping
    gc.collect()
    return summary


def assemble(per_phase_by_cue: dict) -> dict:
    reports = {}
    for cue, per_phase in per_phase_by_cue.items():
        per_phase = sorted(per_phase, key=lambda x: x["peak_rate_hz"])
        values = np.array([x["mbon_response_spikes"] for x in per_phase], dtype=np.float64)
        reports[cue] = {"phases": per_phase, "mbon_response_spikes": float(values.mean()),
                        "mbon_response_sd": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
                        "kc_active": float(np.mean([x["kc_active"] for x in per_phase])),
                        "teacher_spikes": float(np.mean([x["teacher_spikes"] for x in per_phase])),
                        "sha256": "|".join(x["sha256"] for x in per_phase)}
    return reports


def responses_line(tests: dict) -> dict:
    return {k: (round(v["mbon_response_spikes"], 1), round(v["mbon_response_sd"], 1)) for k, v in tests.items()}


def run(plan_path: Path, output: Path, workers: int, gpu_workers: int = 0) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["schema"] != "flybrain.odor_conditioning_probe.v1" or plan["side"] not in ("L", "R"):
        raise ValueError("Unsupported plan")
    config = load_configuration(ROOT / plan["brain_configuration"])
    names = [arm["name"] for arm in plan["conditions"]]
    if len(set(names)) != len(names):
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
    provenance_paths = [Path(__file__).resolve(), ROOT / "scripts/run_conditioning_probe_v2.py", ROOT / "flybrain/brain_configuration.py",
                        ROOT / "flybrain/conditioning.py", ROOT / "flybrain/damped.py", ROOT / "flybrain/native/kernel_damped.cpp",
                        ROOT / "flybrain/odor_world.py", ROOT / "flybrain/timing_plasticity.py", ROOT / "scripts/probe_olfactory_route.py",
                        plan_path, ROOT / plan["brain_configuration"], graph, dll, circuit / "manifest.json"]
    provenance = {str(p.relative_to(ROOT)): file_sha256(p) for p in provenance_paths}
    write_json(output / "provenance.json", provenance)
    phases = [float(x) for x in plan.get("test_peak_rates_hz", [plan["peak_rate_hz"]])]
    if not phases or any(x <= 10 or x > 200 for x in phases):
        raise ValueError("test_peak_rates_hz must be within the source ORN range")
    rule_name = plan.get("rule", "candidate_eligibility")
    if rule_name not in ("candidate_eligibility", "measured_timing", "measured_event"):
        raise ValueError("rule must be candidate_eligibility, measured_timing or measured_event")
    cues = plan["test_cues"]
    started = time.perf_counter()
    result = {"schema": "flybrain.odor_conditioning_result.v1", "status": "running", "boundary": plan["boundary"],
              "cue_types": {"A": plan["cue_a"], "B": plan["cue_b"]}, "rule": rule_name, "test_peak_rates_hz": phases,
              "conditions": {}, "provenance": provenance, "workers": workers, "gpu_workers": gpu_workers}
    counter = multiprocessing.Value("i", 0)
    with ProcessPoolExecutor(max_workers=workers, initializer=_worker_init, initargs=(counter, gpu_workers)) as pool:
        # Stage 0: the odor pulses (one bisection each) are computed once in the pool and handed to every job as a
        # sparse (indices, per-bin float32) pair; the dense per-bin vectors of the serial script cost 4 GB per worker.
        peaks = sorted(set([float(plan["peak_rate_hz"])] + phases))
        series_futs = {(cue, pk): pool.submit(series_job, plan_path, cue, pk) for cue in ("A", "B") for pk in peaks}
        series = {key: fut.result()[:2] for key, fut in series_futs.items()}
        for cue in ("A", "B"):
            record = series_futs[(cue, float(plan["peak_rate_hz"]))].result()[2]
            write_json(output / f"cue-{cue}-series.json", {k: v for k, v in record.items() if not hasattr(v, "shape")})
        del series_futs
        base_peak = float(plan["peak_rate_hz"])
        # Stage 1: baseline tests and every training arm are independent of each other.
        base_futs = {(cue, ph): pool.submit(test_job, plan_path, output, "baseline", cue, ph, None, series[(cue, ph)]) for cue in cues for ph in phases}
        train_futs = {name: pool.submit(train_job, plan_path, output, name, series[(arm["cue"], base_peak)])
                      for name, arm in zip(names, plan["conditions"])}
        baseline = assemble({cue: [base_futs[(cue, ph)].result() for ph in phases] for cue in cues})
        result["baseline"] = baseline
        _rlog(f"conditioning start: {plan.get('cue_a','A')} vs {plan.get('cue_b','B')}", kind="run", rule=rule_name, arms=len(names))
        print(json.dumps({"phase": "baseline", "responses": responses_line(baseline),
                          "kc": {k: v["kc_active"] for k, v in baseline.items()}}), flush=True)
        # Stage 2: an arm's tests start as soon as its training finishes; weight-reset tests are independent.
        test_futs, summaries = {}, {}
        for name, fut in train_futs.items():
            summaries[name] = fut.result()
            test_futs[name] = {(cue, ph): pool.submit(test_job, plan_path, output, name, cue, ph, name, series[(cue, ph)]) for cue in cues for ph in phases}
        reset_futs = {(cue, ph): pool.submit(test_job, plan_path, output, "weight-reset", cue, ph, None, series[(cue, ph)]) for cue in cues for ph in phases}
        for name in names:
            summary = summaries[name]
            summary["tests"] = assemble({cue: [test_futs[name][(cue, ph)].result() for ph in phases] for cue in cues})
            summary["mbon_spike_changes"] = {k: v["mbon_response_spikes"] - baseline[k]["mbon_response_spikes"] for k, v in summary["tests"].items()}
            result["conditions"][name] = summary
            write_json(output / "run.json", result)
            _r=responses_line(summary["tests"]); _rlog(f"arm {name}", kind="run", A=_r.get("A",["?"])[0], B=_r.get("B",["?"])[0])
            print(json.dumps({"phase": name, "changed": summary["changed_edge_count"], "below0.9": summary["edges_below_0.9"],
                              "above1.1": summary["edges_above_1.1"], "teacher": summary["teacher_spikes_training"],
                              "responses": responses_line(summary["tests"])}), flush=True)
        result["weight_reset"] = assemble({cue: [reset_futs[(cue, ph)].result() for ph in phases] for cue in cues})
    ctx = context(plan_path, output)
    result["background"] = ctx["background_record"]
    result["eligible_edges"] = int(len(ctx["edges"]))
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
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=int(os.environ.get("FLYBRAIN_WORKERS", "0")),
                        help="0 (default): cpu_count - 2, capped by available memory over PER_WORKER_BYTES")
    parser.add_argument("--gpu-workers", type=int, default=int(os.environ.get("FLYBRAIN_GPU_WORKERS", "1")))
    args = parser.parse_args()
    if args.workers < 1:
        args.workers = default_workers(PER_WORKER_BYTES)
    lower_process_priority()  # the pool's children inherit the priority class; _worker_init sets it again
    output = ROOT / "outputs/conditioning-probe-v2" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output), "workers": args.workers, "gpu_workers": args.gpu_workers}), flush=True)
    try:
        result = run(args.plan.resolve(), output, args.workers, args.gpu_workers)
    except Exception as error:
        if output.is_dir():
            write_json(output / "failure.json", {"error": repr(error)})
        raise
    print(json.dumps({"status": result["status"], "wall_seconds": round(result["wall_seconds"]), "checks": result["checks"]}), flush=True)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
