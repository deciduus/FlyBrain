"""CPU parity of the batched GPU kernel (flybrain.damped_gpu_batch.DampingGPUBatch).

K = 4 brains in one batch on the conditioning brain configuration
(benchmarks/olfactory-route-rest-afferent-all.json): two with the configured
base weights, two with plastic weights restored from an existing conditioning
state file. All four receive the same ORN_VA6 pulse plus the declared
spontaneous background for 2 s (400 bins of 5 ms). Every brain's per-bin
per-cell spike counts and its final state must equal the CPU kernel's run of
the same brain (SPIKE_TOLERANCE = 0, states bit for bit).

A second test runs scripts/run_conditioning_probe_gpu.py for the baseline stage
of benchmarks/conditioning-probe-v12.json and asserts that the baseline test
files have the sha256 of the CPU run's files (outputs/conditioning-probe-v2/
20260914T045524559987Z-04ab8418, the v12 CPU run; when that is absent, the v11
run 20260914T044023948177Z-77d078f0 with benchmarks/conditioning-probe-v11.json).

Run in .runtime/brain/venv. FLYBRAIN_PARITY_BINS shortens the first test.
"""
from __future__ import annotations

import gc
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SOURCE = ROOT / ".runtime/brain/source"
GRAPH = SOURCE / "outputs/doom/malecns_v1/graph.npz"
DLL = SOURCE / "outputs/doom/libneural.dll"
DAMPED = ROOT / ".runtime/brain/flybrain-native/libneural_damped.dll"
PLAN = ROOT / "benchmarks/olfactory-route-rest-afferent-all.json"
PLASTIC_STATE = ROOT / "outputs/conditioning-probe-v2/20260914T044023948177Z-77d078f0/forward-plastic-state.npz"
ODOR = "ORN_VA6"
ONSET_MS, DURATION_MS, TAIL_MS, STEP_MS = 500.0, 1000.0, 500.0, 5.0
SPIKE_TOLERANCE = 0  # declared: exact integer equality of every per-bin per-cell count
K = 4
CPU_RUNS = [(ROOT / "outputs/conditioning-probe-v2/20260914T045524559987Z-04ab8418", ROOT / "benchmarks/conditioning-probe-v12.json"),
            (ROOT / "outputs/conditioning-probe-v2/20260914T044023948177Z-77d078f0", ROOT / "benchmarks/conditioning-probe-v11.json")]


def _have_gpu() -> bool:
    try:
        from flybrain.damped_gpu import opencl_device
        return bool(opencl_device().type & 4)
    except Exception:
        return False


def inputs_for(model):
    from flybrain.brain_configuration import load_configuration
    from flybrain.odor_world import ReceptorIndex, pulse_current_series
    from scripts.probe_olfactory_route import background_currents, load_annotations
    plan = load_configuration(PLAN)
    ids = np.asarray(model.ids)
    types, _, classes = load_annotations(ROOT, ids)
    receptors = ReceptorIndex.from_annotations(ROOT)
    background, _ = background_currents(plan, int(model.n), types, classes, receptors)
    series, _ = pulse_current_series(receptors, ODOR, ONSET_MS, DURATION_MS, float(plan["peak_rate_hz"]), STEP_MS, tail_ms=TAIL_MS)
    inputs = [np.ascontiguousarray(vector + background, dtype=np.float32) for vector in series]
    limit = int(os.environ.get("FLYBRAIN_PARITY_BINS", "0"))
    return inputs[:limit] if limit > 0 else inputs


def fresh_cpu():
    from flybrain.brain_configuration import configure_brain, load_configuration
    from flybrain.brain_probe import import_native_brain
    NativeBrain = import_native_brain(SOURCE, DLL)
    model = NativeBrain(GRAPH)
    damping, _ = configure_brain(load_configuration(PLAN), model, GRAPH)
    return model, damping


def plastic_weights():
    with np.load(PLASTIC_STATE, allow_pickle=False) as saved:
        return np.asarray(saved["eligible_edge_indices"], dtype=np.int64), np.asarray(saved["current_weights"], dtype=np.float32)


def cpu_run(restore: bool, inputs):
    from flybrain.timing_plasticity import restore_weights
    model, damping = fresh_cpu()
    if restore:
        restore_weights(model, PLASTIC_STATE)
    counts = np.zeros((len(inputs), int(model.n)), dtype=np.int32)
    wall = 0.0
    for row, drive in enumerate(inputs):
        counts[row], elapsed = damping.step_with_current(drive, STEP_MS)
        wall += elapsed
    n = int(model.nactive[0])
    state = {"v": model.v.copy(), "g": model.g.copy(), "g2": damping.g2.copy(), "refractory": model.refractory.copy(),
             "last": model.last.copy(), "adapt": damping.adapt.copy(), "resource": damping.resource.copy(),
             "gap_current": damping.gap_current.copy(), "active_flag": model.active_flag.copy(),
             "active": model.active[:n].copy(), "queue_count": model.queue_count.copy(), "ln_trace": damping.ln_trace.copy()}
    del model, damping
    gc.collect()
    return counts, state, wall


def compare(cpu_counts: np.ndarray, gpu_counts: np.ndarray) -> dict:
    diff = cpu_counts.astype(np.int64) - gpu_counts.astype(np.int64)
    bad = np.flatnonzero(diff.any(axis=1))
    return {"bins": int(cpu_counts.shape[0]), "cpu_spikes": int(cpu_counts.sum()), "gpu_spikes": int(gpu_counts.sum()),
            "max_abs_count_difference": int(np.abs(diff).max()), "first_divergent_bin": int(bad[0]) if len(bad) else None,
            "divergent_bins": int(len(bad))}


@unittest.skipUnless(GRAPH.is_file() and DLL.is_file() and DAMPED.is_file() and PLASTIC_STATE.is_file() and _have_gpu(),
                     "brain runtime, damped kernel, a plastic-state file and an OpenCL GPU required")
class DampedGPUBatchParityTests(unittest.TestCase):
    def test_four_brains_two_seconds(self):
        from flybrain.damped_gpu_batch import DampingGPUBatch
        template_model, template = fresh_cpu()
        inputs = inputs_for(template_model)
        cpu = {"base": cpu_run(False, inputs), "plastic": cpu_run(True, inputs)}
        edges, current = plastic_weights()
        batch = DampingGPUBatch(template, K)
        kinds = ["base", "base", "plastic", "plastic"]
        for slot, kind in enumerate(kinds):
            if kind == "plastic":
                batch.set_weights(slot, edges, current)
        self.assertTrue(np.array_equal(batch.slot_weights(2)[edges], current))
        self.assertTrue(np.array_equal(batch.slot_weights(0), template_model.weight))
        gpu_counts = np.zeros((K, len(inputs), int(template_model.n)), dtype=np.int32)
        wall = 0.0
        for row, drive in enumerate(inputs):
            counts, elapsed = batch.step(range(K), np.ascontiguousarray(np.tile(drive, (K, 1))), STEP_MS)
            gpu_counts[:, row] = counts
            wall += elapsed
        seconds = len(inputs) * STEP_MS / 1000.0
        result = {"simulated_seconds": seconds, "slots": {}, "gpu_seconds_per_simulated_second_all_slots": wall / seconds,
                  "gpu_brain_seconds_per_wall_second": K * seconds / wall,
                  "cpu_seconds_per_simulated_second": {k: v[2] / seconds for k, v in cpu.items()},
                  "gpu": {k: v for k, v in batch.parameters().items() if k in ("device", "slots", "bins", "replays", "powf_checked", "powf_mismatches", "max_deliveries")}}
        for slot, kind in enumerate(kinds):
            cpu_counts, cpu_state, _ = cpu[kind]
            state = batch.slot_state(slot)
            entry = compare(cpu_counts, gpu_counts[slot])
            entry["kind"] = kind
            entry["state_equal"] = {k: bool(np.array_equal(cpu_state[k], state[k])) for k in cpu_state}
            result["slots"][slot] = entry
        print(json.dumps(result, indent=1), flush=True)
        self.assertFalse(np.array_equal(cpu["base"][0], cpu["plastic"][0]), "the restored weights must change the response")
        for slot, entry in result["slots"].items():
            self.assertLessEqual(entry["max_abs_count_difference"], SPIKE_TOLERANCE, slot)
            self.assertEqual(entry["divergent_bins"], 0, slot)
            for key, equal in entry["state_equal"].items():
                self.assertTrue(equal, f"slot {slot} {key}")

    def test_baseline_files_match_cpu_run(self):
        from flybrain.brain_probe import file_sha256
        reference = next(((run, plan) for run, plan in CPU_RUNS if (run / "baseline-test-A-peak64.npz").is_file()), None)
        if reference is None:
            self.skipTest("no CPU conditioning run to compare with")
        run, plan = reference
        output = ROOT / "outputs/conditioning-probe-v2" / f"parity-{int(time.time())}"
        cmd = [sys.executable, str(ROOT / "scripts/run_conditioning_probe_gpu.py"), "--plan", str(plan), "--stages", "baseline",
               "--output", str(output), "--slots", str(int(os.environ.get("FLYBRAIN_GPU_SLOTS", "10")))]
        try:
            subprocess.run(cmd, check=True, cwd=str(ROOT), timeout=3600)
            files = sorted(p.name for p in run.glob("baseline-test-*.npz"))
            self.assertTrue(files)
            mismatched = [name for name in files if file_sha256(run / name) != file_sha256(output / name)]
            print(json.dumps({"reference": str(run.relative_to(ROOT)), "baseline_files": len(files), "mismatched": mismatched}), flush=True)
            self.assertEqual(mismatched, [])
        finally:
            shutil.rmtree(output, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
