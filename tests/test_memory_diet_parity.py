"""Bit-exactness of the memory diet: shared graph plus cached configuration versus the original path.

Builds benchmarks/olfactory-route-rest-afferent-all.json twice: the old way
(NativeBrain decodes graph.npz, configure_brain recomputes every index set from
the rule functions) and the new way (flybrain.shared_graph memory-maps the
derived .npy copies, configure_brain applies the cached index sets). Both are
driven with the ORN_VA6 odor pulse plus the declared spontaneous background for
1 s of simulated time. The declared tolerance is exact equality: every per-bin
per-cell spike count, the configuration records, the final weight vectors and
the final native state. Wall time of both builds and both runs is printed.
The GPU wrapper must still construct from the shared brain when a GPU is
present. Run in .runtime/brain/venv.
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
PLAN = ROOT / "benchmarks/olfactory-route-rest-afferent-all.json"
ODOR = "ORN_VA6"
ONSET_MS, DURATION_MS, TAIL_MS, STEP_MS = 200.0, 500.0, 300.0, 5.0  # 1 s of simulated time


def _have_gpu() -> bool:
    try:
        from flybrain.damped_gpu import opencl_device
        return bool(opencl_device().type & 4)  # CL_DEVICE_TYPE_GPU
    except Exception:
        return False


def _drive(config: dict, model) -> list[np.ndarray]:
    from flybrain.odor_world import ReceptorIndex, pulse_current_series
    from scripts.probe_olfactory_route import background_currents, load_annotations
    ids = np.asarray(model.ids)
    types, _, classes = load_annotations(ROOT, ids)
    receptors = ReceptorIndex.from_annotations(ROOT)
    background, _ = background_currents(config, int(model.n), types, classes, receptors)
    vectors, _ = pulse_current_series(receptors, ODOR, ONSET_MS, DURATION_MS, float(config["peak_rate_hz"]), STEP_MS, tail_ms=TAIL_MS)
    return [np.ascontiguousarray(v + background, dtype=np.float32) for v in vectors]


def _run(damping, drive: list[np.ndarray]) -> np.ndarray:
    counts = np.zeros((len(drive), int(damping.brain.n)), dtype=np.int32)
    for row, current in enumerate(drive):
        counts[row], _ = damping.step_with_current(current, STEP_MS)
    return counts


def _fingerprint(model, damping) -> dict:
    from flybrain.brain_probe import array_sha256, state_fingerprint
    out = state_fingerprint(model)
    out["weight"] = array_sha256(np.asarray(model.weight))
    for name in ("adapt", "resource", "resource_time", "g2", "gap_current", "ln_trace"):
        out[name] = array_sha256(np.asarray(getattr(damping, name)))
    out["cursor"] = model.cursor
    return out


@unittest.skipUnless(GRAPH.is_file() and DLL.is_file() and DAMPED.is_file(), "isolated brain runtime not present")
class MemoryDietParityTests(unittest.TestCase):
    def test_shared_graph_and_cached_configuration_are_bit_exact(self):
        from flybrain.brain_configuration import configure_brain, load_configuration
        from flybrain.brain_probe import import_native_brain
        from flybrain.shared_graph import load_shared_graph, make_brain
        NativeBrain = import_native_brain(SOURCE, DLL)
        config = load_configuration(PLAN)
        timings = {}

        started = time.perf_counter()
        old_model = NativeBrain(GRAPH)
        old_damping, old_record = configure_brain(config, old_model, GRAPH, cache=False)
        timings["old_build_s"] = time.perf_counter() - started
        drive = _drive(config, old_model)
        started = time.perf_counter()
        old_counts = _run(old_damping, drive)
        timings["old_run_1s_s"] = time.perf_counter() - started
        old_state = _fingerprint(old_model, old_damping)
        old_weight = np.array(old_model.weight)
        del old_model, old_damping
        gc.collect()

        started = time.perf_counter()
        shared = load_shared_graph(GRAPH)
        new_model = make_brain(NativeBrain, shared)
        new_damping, new_record = configure_brain(config, new_model, GRAPH)  # cached index sets
        timings["new_build_s"] = time.perf_counter() - started
        self.assertFalse(new_model.ptr.flags.writeable)
        self.assertFalse(new_model.post.flags.writeable)
        self.assertTrue(new_model.weight.flags.writeable)
        self.assertTrue(np.array_equal(old_weight, new_model.weight))
        started = time.perf_counter()
        new_counts = _run(new_damping, drive)
        timings["new_run_1s_s"] = time.perf_counter() - started
        new_state = _fingerprint(new_model, new_damping)

        self.assertEqual(json.dumps(old_record, sort_keys=True, default=str), json.dumps(new_record, sort_keys=True, default=str))
        self.assertTrue(np.array_equal(old_counts, new_counts), "per-bin per-cell spike counts differ")
        self.assertEqual(old_state, new_state)
        self.assertGreater(int(old_counts.sum()), 0)
        print(json.dumps({"parity": "exact", "spikes": int(old_counts.sum()), "bins": len(drive), **{k: round(v, 2) for k, v in timings.items()}}), flush=True)

        # A second cached build must reproduce the first (cache read path, no recompute).
        again = make_brain(NativeBrain, shared)
        again_damping, again_record = configure_brain(config, again, GRAPH)
        self.assertTrue(np.array_equal(again.weight, new_model.weight))
        self.assertEqual(json.dumps(again_record, sort_keys=True, default=str), json.dumps(new_record, sort_keys=True, default=str))
        self.assertEqual(int(again_damping.slow_flag.sum()), int(new_damping.slow_flag.sum()))

    @unittest.skipUnless(_have_gpu(), "no OpenCL GPU")
    def test_gpu_wrapper_constructs_from_shared_brain(self):
        from flybrain.brain_configuration import configure_brain, load_configuration
        from flybrain.brain_probe import import_native_brain
        from flybrain.damped_gpu import DampingGPU
        from flybrain.shared_graph import load_shared_graph, make_brain
        NativeBrain = import_native_brain(SOURCE, DLL)
        config = load_configuration(PLAN)
        model = make_brain(NativeBrain, load_shared_graph(GRAPH))
        damping, record = configure_brain(config, model, GRAPH, damping_class=DampingGPU)
        self.assertIsInstance(damping, DampingGPU)
        self.assertIn("damping", record)
        drive = np.zeros(int(model.n), dtype=np.float32)
        counts, _ = damping.step_with_current(drive, STEP_MS)
        self.assertEqual(counts.shape, (int(model.n),))


if __name__ == "__main__":
    unittest.main()
