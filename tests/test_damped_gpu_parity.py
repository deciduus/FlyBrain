"""CPU/GPU parity of the damped kernel on the calibrated olfactory-route brain.

Builds benchmarks/olfactory-route-rest-graded.json twice through
flybrain.brain_configuration.configure_brain (one CPU Damping, one DampingGPU),
drives both with the same ORN_VA6 odor pulse plus the declared spontaneous
background for 2 s of simulated time, and compares per-bin per-cell spike
counts. The declared tolerance is exact integer equality (SPIKE_TOLERANCE = 0);
the final device state is also compared bit for bit. Wall time per simulated
second is printed for both kernels. Run in .runtime/brain/venv; the run takes
about a minute.
"""
from __future__ import annotations

import gc
import json
from pathlib import Path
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
PLAN = ROOT / "benchmarks/olfactory-route-rest-graded.json"
ODOR = "ORN_VA6"
ONSET_MS, DURATION_MS, TAIL_MS, STEP_MS = 500.0, 1000.0, 500.0, 5.0
SPIKE_TOLERANCE = 0  # declared: exact integer equality of every per-bin per-cell count


def _have_gpu() -> bool:
    try:
        from flybrain.damped_gpu import opencl_device
        return bool(opencl_device().type & 4)  # CL_DEVICE_TYPE_GPU
    except Exception:
        return False


def build(kind: str):
    """Fresh configured brain; kind is 'cpu' or 'gpu'. Returns (model, damping, inputs, record)."""
    from flybrain.brain_configuration import load_configuration
    from flybrain.brain_probe import import_native_brain
    from flybrain.odor_world import ReceptorIndex, pulse_current_series
    from scripts.probe_olfactory_route import background_currents, load_annotations
    import flybrain.brain_configuration as configuration

    plan = load_configuration(PLAN)
    NativeBrain = import_native_brain(SOURCE, DLL)
    model = NativeBrain(GRAPH)
    if kind == "gpu":
        from flybrain.damped_gpu import DampingGPU
        damping, record = configuration.configure_brain(plan, model, GRAPH, damping_class=DampingGPU)
    else:
        damping, record = configuration.configure_brain(plan, model, GRAPH)
    ids = np.asarray(model.ids)
    types, _, classes = load_annotations(ROOT, ids)
    receptors = ReceptorIndex.from_annotations(ROOT)
    background, background_record = background_currents(plan, int(model.n), types, classes, receptors)
    series, series_record = pulse_current_series(receptors, ODOR, ONSET_MS, DURATION_MS, float(plan["peak_rate_hz"]),
                                                 STEP_MS, tail_ms=TAIL_MS)
    inputs = [np.ascontiguousarray(vector + background, dtype=np.float32) for vector in series]
    record = {"configuration": record, "background": background_record,
              "odor": {k: v for k, v in series_record.items() if k != "rate_hz"}}
    return model, damping, inputs, record


def run(model, damping, inputs):
    counts = np.zeros((len(inputs), int(model.n)), dtype=np.int32)
    wall = 0.0
    for row, drive in enumerate(inputs):
        observed, elapsed = damping.step_with_current(drive, STEP_MS)
        counts[row] = observed
        wall += elapsed
    return counts, wall


def state_of(model, damping) -> dict[str, np.ndarray]:
    n = int(model.nactive[0])
    return {"v": model.v.copy(), "g": model.g.copy(), "g2": damping.g2.copy(), "refractory": model.refractory.copy(),
            "last": model.last.copy(), "adapt": damping.adapt.copy(), "resource": damping.resource.copy(),
            "gap_current": damping.gap_current.copy(), "active_flag": model.active_flag.copy(),
            "active": model.active[:n].copy(), "queue_count": model.queue_count.copy(), "ln_trace": damping.ln_trace.copy()}


def compare(cpu_counts: np.ndarray, gpu_counts: np.ndarray) -> dict:
    diff = cpu_counts.astype(np.int64) - gpu_counts.astype(np.int64)
    bad = np.flatnonzero(diff.any(axis=1))
    return {"bins": int(cpu_counts.shape[0]), "cells": int(cpu_counts.shape[1]),
            "cpu_spikes": int(cpu_counts.sum()), "gpu_spikes": int(gpu_counts.sum()),
            "max_abs_count_difference": int(np.abs(diff).max()),
            "first_divergent_bin": int(bad[0]) if len(bad) else None,
            "divergent_bins": int(len(bad)), "divergent_cell_bins": int((diff != 0).sum())}


@unittest.skipUnless(GRAPH.is_file() and DLL.is_file() and DAMPED.is_file() and _have_gpu(),
                     "brain runtime, damped kernel and an OpenCL GPU required")
class DampedGPUParityTests(unittest.TestCase):
    def test_calibrated_brain_two_seconds(self):
        model_cpu, cpu, inputs, record = build("cpu")
        cpu_counts, cpu_wall = run(model_cpu, cpu, inputs)
        cpu_state = state_of(model_cpu, cpu)
        del model_cpu, cpu
        gc.collect()
        model_gpu, gpu, inputs_gpu, _ = build("gpu")
        for a, b in zip(inputs, inputs_gpu):
            self.assertTrue(np.array_equal(a, b))
        gpu_counts, gpu_wall = run(model_gpu, gpu, inputs_gpu)
        gpu.sync_to_host()
        gpu_state = state_of(model_gpu, gpu)
        seconds = len(inputs) * STEP_MS / 1000.0
        result = compare(cpu_counts, gpu_counts)
        result.update({"simulated_seconds": seconds, "cpu_seconds_per_simulated_second": cpu_wall / seconds,
                       "gpu_seconds_per_simulated_second": gpu_wall / seconds,
                       "gpu": {k: v for k, v in gpu.parameters().items() if k in ("device", "bins", "replays", "powf_checked", "powf_mismatches")},
                       "state_equal": {k: bool(np.array_equal(cpu_state[k], gpu_state[k])) for k in cpu_state}})
        print(json.dumps(result, indent=1), flush=True)
        self.assertLessEqual(result["max_abs_count_difference"], SPIKE_TOLERANCE)
        self.assertEqual(result["divergent_bins"], 0)
        for key, equal in result["state_equal"].items():
            self.assertTrue(equal, key)


if __name__ == "__main__":
    unittest.main()
