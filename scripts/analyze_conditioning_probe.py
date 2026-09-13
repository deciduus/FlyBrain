"""Independent, read-only audit of a completed synthetic conditioning run.

The audit replays the recorded five-millisecond spike-count deltas and the
declared plasticity rule.  It never imports or runs a brain; it only checks
the saved traces, weights, hashes, schedules, and fresh-state test records.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_array(a: np.ndarray) -> str:
    a = np.ascontiguousarray(a)
    h = hashlib.sha256()
    h.update(str(a.dtype).encode("ascii"))
    h.update(str(tuple(a.shape)).encode("ascii"))
    h.update(a.tobytes(order="C"))
    return h.hexdigest()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("run", type=Path)
    p.add_argument("--output", type=Path)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    run_dir = (ROOT / args.run).resolve() if not args.run.is_absolute() else args.run.resolve()
    run_json_path = run_dir / "run.json"
    protocol_path = run_dir / "protocol.json"
    inputs_path = run_dir / "inputs.npz"
    run = json.loads(run_json_path.read_text(encoding="utf-8"))
    plan = json.loads(protocol_path.read_text(encoding="utf-8"))
    inp = np.load(inputs_path, allow_pickle=False)
    currents = inp["currents"]
    edges = inp["eligible_edges"]
    pres = inp["pre_indices"]
    base = inp["base_weights"].astype(np.float32)
    selected_root_ids = inp["selected_ids"]
    cue_arrays = {name: inp[f"cue_{name}"] for name in ("A", "B", "C")}
    first_training = np.load(run_dir / "forward-training.npz", allow_pickle=False)
    selected_graph = first_training["selected_indices"].astype(np.int64)
    teacher = int(selected_graph[-2])
    mbon = int(selected_graph[-1])
    dt = int(plan["step_ms"])
    tau = float(plan["eligibility_tau_ms"])
    decay = float(np.exp(-dt / tau))
    eta = float(plan["eta"])
    minimum = float(plan["minimum_fraction"])

    checks: dict[str, bool] = {}
    failures: list[str] = []

    def check(name: str, condition: bool, detail: str = "") -> None:
        checks[name] = bool(condition)
        if not condition:
            failures.append(f"{name}: {detail}" if detail else name)

    check("run_complete", run.get("status") == "complete", str(run.get("status")))
    check("five_conditions", set(run.get("conditions", {})) == {"forward", "frozen", "backward", "unpaired", "no_teacher_current"})
    check("currents_shape", currents.shape == (6, 166700), str(currents.shape))
    check("eligible_edge_count", len(edges) == 792 and len(pres) == 792, f"{len(edges)}/{len(pres)}")
    check("selected_order", np.array_equal(selected_graph[:-2], pres) and len(selected_root_ids) == len(selected_graph) and len(np.unique(selected_root_ids)) == len(selected_root_ids))
    check("cue_disjoint_ab", not np.intersect1d(cue_arrays["A"], cue_arrays["B"]).size)
    check("cue_c_declared", np.array_equal(cue_arrays["C"][:16], cue_arrays["A"][:16]) and not np.intersect1d(cue_arrays["C"][16:], np.concatenate((cue_arrays["A"], cue_arrays["B"]))).size)
    check("teacher_root_id", int(selected_root_ids[-2]) == plan["teacher_id"])
    check("mbon_root_id", int(selected_root_ids[-1]) == plan["mbon_id"])
    check("input_file_hash", sha256_file(inputs_path) == run["input_manifest"]["inputs_file_sha256"])
    check("current_vector_hashes", [sha256_array(x) for x in currents] == run["input_manifest"]["currents_sha256"])
    check("protocol_matches_original", plan == json.loads((ROOT / "benchmarks/conditioning-probe.json").read_text()))

    # Recompute each arm's rule from exact per-bin (not cumulative) counts.
    recomputed: dict[str, dict] = {}
    for arm_name in plan["conditions"]:
        name = arm_name["name"]
        training = run_dir / f"{name}-training.npz"
        z = np.load(training, allow_pickle=False)
        # selected_counts stores the exact per-bin NativeBrain counts for the
        # selected graph indices; full_neuron_totals is only a final summary.
        selected_totals = z["selected_counts"].astype(np.int64)
        codes = z["input_codes"].astype(np.int8)
        saved_weights = z["eligible_weights"].astype(np.float32)
        saved_trace = z["eligibility_trace"].astype(np.float64)
        delta = selected_totals
        check(f"{name}_nonnegative_counts", bool(np.all(delta >= 0)))
        check(f"{name}_selected_indices", np.array_equal(z["selected_indices"], selected_graph))
        check(f"{name}_counts_conserve", np.array_equal(delta.sum(axis=0), z["full_neuron_totals"][selected_graph]))
        expected_codes = np.zeros(plan["training_duration_ms"] // dt, dtype=np.int8)
        expected_codes[arm_name["cue_start_ms"] // dt:(arm_name["cue_start_ms"] + plan["cue_duration_ms"]) // dt] = 1
        for onset in arm_name["teacher_starts_ms"]:
            expected_codes[onset // dt:(onset + plan["teacher_pulse_ms"]) // dt] |= 2
        check(f"{name}_exact_input_schedule", np.array_equal(codes, expected_codes))
        check(f"{name}_exact_bin_times", np.array_equal(z["bin_end_ms"], np.arange(1, len(codes) + 1) * dt))
        check(f"{name}_raw_teacher_total", int(delta[:, -2].sum()) == run["conditions"][name]["training"]["teacher_spikes"])
        check(f"{name}_raw_mbon_total", int(delta[:, -1].sum()) == run["conditions"][name]["training"]["mbon_response_spikes"])
        weights = base.copy()
        trace = np.zeros(base.shape, dtype=np.float64)
        expected_weights = np.empty_like(saved_weights)
        expected_trace = np.empty_like(saved_trace)
        scheduled_teacher_bins = 0
        endogenous_teacher_bins = 0
        teacher_scheduled_spikes = 0
        teacher_unscheduled_spikes = 0
        cue_kc_spikes = 0
        no_cue_kc_spikes = 0
        for i, code in enumerate(codes):
            step = delta[i]
            pre = step[: len(pres)].astype(np.float64)
            teacher_count = int(step[len(pres)])
            trace = trace * decay + pre
            scheduled = bool(int(code) & 2)
            cue_active = bool(int(code) & 1)
            scheduled_teacher_bins += int(scheduled)
            endogenous_teacher_bins += int(teacher_count > 0 and not scheduled)
            if scheduled:
                teacher_scheduled_spikes += teacher_count
            else:
                teacher_unscheduled_spikes += teacher_count
            if cue_active:
                cue_kc_spikes += int(pre.sum())
            else:
                no_cue_kc_spikes += int(pre.sum())
            if arm_name["learning"] and teacher_count > 0:
                exponent = np.minimum(eta * trace * teacher_count, 745.0)
                # Match the implementation's float32 division and assignment.
                fraction = np.asarray(weights / base, dtype=np.float64) * np.exp(-exponent)
                weights = np.asarray(base * np.clip(fraction, minimum, 1.0), dtype=np.float32)
            expected_weights[i] = weights
            expected_trace[i] = trace
        weight_error = float(np.max(np.abs(expected_weights - saved_weights)))
        trace_error = float(np.max(np.abs(expected_trace - saved_trace)))
        check(f"{name}_weight_replay", np.array_equal(expected_weights.astype(np.float32), saved_weights.astype(np.float32)), str(weight_error))
        check(f"{name}_trace_replay", np.allclose(expected_trace, saved_trace, rtol=0, atol=1e-12), str(trace_error))
        recomputed[name] = {
            "training_bins": int(len(codes)),
            "scheduled_teacher_bins": scheduled_teacher_bins,
            "endogenous_teacher_bins_outside_schedule": endogenous_teacher_bins,
            "teacher_spikes_scheduled_bins": teacher_scheduled_spikes,
            "teacher_spikes_outside_scheduled_bins": teacher_unscheduled_spikes,
            "eligible_kc_spikes_with_direct_cue": cue_kc_spikes,
            "eligible_kc_spikes_without_direct_cue": no_cue_kc_spikes,
            "min_fraction": float(np.min(weights.astype(np.float64) / base.astype(np.float64))),
            "floor_edge_count": int(np.count_nonzero((weights.astype(np.float64) / base.astype(np.float64)) <= minimum + 1e-6)),
            "max_weight_replay_abs_error": weight_error,
            "max_trace_replay_abs_error": trace_error,
            "recorded_teacher_spikes": int(run["conditions"][name]["training"]["teacher_spikes"]),
            "recorded_mbon_response_spikes": int(run["conditions"][name]["training"]["mbon_response_spikes"]),
            "never_directly_stimulated_kc_cells_that_spiked": int(np.count_nonzero(delta[:, :len(pres)][:, ~np.isin(pres, cue_arrays["A"])].sum(axis=0))),
        }

        state_path = run_dir / f"{name}-plastic-state.npz"
        state = np.load(state_path, allow_pickle=False)
        recorded_state_hash = run["conditions"][name]["state_file_sha256"]
        check(f"hash_{state_path.name}", sha256_file(state_path) == recorded_state_hash)
        check(f"{name}_saved_weights_match_training", np.array_equal(state["current_weights"], saved_weights[-1].astype(state["current_weights"].dtype)))
        check(f"{name}_saved_edges_match_inputs", np.array_equal(state["eligible_edge_indices"], edges) and np.array_equal(state["pre_kc_indices"], pres))
        expected_min = recomputed[name]["min_fraction"]
        check(f"{name}_fraction_recorded", abs(expected_min - float(run["conditions"][name]["minimum_fraction"])) < 2e-6)

        # Every recorded artifact's declared hash must still match its bytes.
        for section in (run["conditions"][name]["tests"], {"training": run["conditions"][name]["training"]}):
            records = section.values() if isinstance(section, dict) else []
            for rec in records:
                if isinstance(rec, dict) and "path" in rec and "sha256" in rec:
                    path = ROOT / Path(rec["path"])
                    check(f"hash_{path.name}", path.exists() and sha256_file(path) == rec["sha256"])

    # Hash every baseline, post-training and weight-reset test, and recover its
    # reported readout from the saved numeric counts rather than summary text.
    for label, records in (("baseline", run["baseline"]), ("weight_reset", run["weight_reset"]),
                           *((k, v["tests"]) for k, v in run["conditions"].items())):
        for cue, record in records.items():
            path = ROOT / record["path"]
            check(f"hash_{label}_{cue}", sha256_file(path) == record["sha256"])
            with np.load(path, allow_pickle=False) as data:
                check(f"digest_{label}_{cue}", sha256_array(data["full_count_sha256"]) == record["full_counts_digest"])
                warm = plan["test_prestimulus_ms"] // dt
                check(f"readout_{label}_{cue}", int(data["selected_counts"][warm:, -1].sum()) == record["mbon_response_spikes"])
    check("parity_file_hash", sha256_file(run_dir / "native-current-parity.npz") == run["native_current_parity"]["file_sha256"])

    # The five condition blocks must report the declared zero/nonzero controls.
    frozen = run["conditions"]["frozen"]
    check("frozen_zero_changed_edges", frozen["changed_edge_count"] == 0)
    check("frozen_exact_baseline_tests", all(frozen["tests"][k]["full_counts_digest"] == run["baseline"][k]["full_counts_digest"] for k in ("A", "B", "C")))
    check("weight_reset_exact_baseline_tests", all(run["weight_reset"][k]["full_counts_digest"] == run["baseline"][k]["full_counts_digest"] for k in ("A", "B", "C")))
    check("runner_reports_all_noneligible_unchanged", all(v["noneligible_weights_unchanged"] for v in run["conditions"].values()))
    provenance_checks = {}
    for raw_path, expected_hash in run.get("provenance", {}).items():
        path = ROOT / Path(raw_path)
        ok = path.exists() and sha256_file(path) == expected_hash
        provenance_checks[raw_path] = ok
        check(f"provenance_{Path(raw_path).name}", ok)
    check("source_hashes_unchanged", all(provenance_checks.values()))

    audit = {
        "schema": "flybrain.synthetic_conditioning_audit.v1",
        "auditor_sha256": sha256_file(Path(__file__).resolve()),
        "run_json_sha256": sha256_file(run_json_path),
        "run": str(run_dir.relative_to(ROOT)),
        "status": "pass" if not failures else "fail",
        "checks": checks,
        "failures": failures,
        "inputs": {"neurons": int(currents.shape[1]), "eligible_edges": int(len(edges)), "cue_size": int(len(cue_arrays["A"])), "teacher_graph_index": teacher, "mbon_graph_index": mbon, "step_ms": dt, "eta": eta, "eligibility_tau_ms": tau, "minimum_fraction": minimum},
        "arms": recomputed,
        "provenance_checks": provenance_checks,
        "interpretation": "Teacher spikes outside scheduled current windows include endogenous activity; direct currents are synthetic model inputs. Weight persistence is a saved-parameter result, not biological-duration memory or behavioral learning.",
    }
    out = args.output or (run_dir / ("audit-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".json"))
    out = out if out.is_absolute() else ROOT / out
    if out.exists():
        raise FileExistsError(out)
    with out.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"output": str(out), "status": audit["status"], "checks": len(checks), "failures": failures}))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
