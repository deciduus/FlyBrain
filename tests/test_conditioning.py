from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / ".runtime" / "brain" / "source"
KERNEL_PATH = SOURCE_ROOT / "outputs" / "doom" / "libneural.dll"
NATIVE_AVAILABLE = SOURCE_ROOT.is_dir() and KERNEL_PATH.is_file()
if NATIVE_AVAILABLE:
    sys.path.insert(0, str(SOURCE_ROOT)) if str(SOURCE_ROOT) not in sys.path else None
    os.environ["DOOM_KERNEL_PATH"] = str(KERNEL_PATH.resolve())
    from doom.native import NativeBrain
else:  # pragma: no cover - the project brain runtime is intentionally optional
    NativeBrain = None

from flybrain.conditioning import (
    CandidateEligibilityPlasticity,
    ELIGIBILITY_TAU_MS,
    _array_spec,
    step_with_current,
)


def toy_graph(directory: Path) -> Path:
    path = directory / "toy.npz"
    np.savez(
        path,
        ptr=np.array([0, 1, 2, 3, 3, 3], dtype=np.int64),
        post=np.array([3, 3, 4], dtype=np.int32),
        weight=np.array([2.0, 4.0, 1.0], dtype=np.float32),
        ids=np.array([1001, 1002, 2001, 3001, 4001], dtype=np.int64),
        retina=np.empty(0, dtype=np.int32),
        uv=np.empty((0, 2), dtype=np.float32),
        lamina=np.array([4], dtype=np.int32),
        sugar=np.empty(0, dtype=np.int32),
        superclass=np.array(["KC", "KC", "DAN", "MBON", "optic"]),
    )
    return path


STATE_ARRAYS = (
    "ptr", "post", "weight", "ids", "v", "g", "refractory", "drive",
    "previous_drive", "queue", "queue_count", "counts", "luminance",
    "active", "active_flag", "nactive", "last",
)


@unittest.skipUnless(NATIVE_AVAILABLE, "isolated NativeBrain runtime is unavailable")
class ConditioningTests(unittest.TestCase):
    def make_rule(self, brain: object, *, enabled: bool = True) -> CandidateEligibilityPlasticity:
        return CandidateEligibilityPlasticity(
            brain,
            np.array([0, 1], dtype=np.int64),
            np.array([0, 1], dtype=np.int64),
            2,
            eta=0.05,
            minimum_fraction=0.1,
            enabled=enabled,
        )

    def test_custom_current_step_matches_native_step_after_equivalent_encoder(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            graph = toy_graph(Path(raw))
            reference = NativeBrain(graph)
            stimulated = NativeBrain(graph)
            expected_counts, _ = reference.step(np.empty(0, dtype=np.float32), 5.0, lamina_bias=9.0)
            current = np.zeros(stimulated.n, dtype=np.float32)
            current[stimulated.lamina] = 9.0
            actual_counts, wall = step_with_current(stimulated, current, 5.0)
            np.testing.assert_array_equal(actual_counts, expected_counts)
            for name in STATE_ARRAYS:
                np.testing.assert_array_equal(getattr(stimulated, name), getattr(reference, name), err_msg=name)
            self.assertEqual(stimulated.cursor, reference.cursor)
            self.assertEqual(stimulated.total_spikes, reference.total_spikes)
            self.assertEqual(stimulated.sim_ms, reference.sim_ms)
            self.assertGreaterEqual(wall, 0.0)

    def test_current_validation_fails_before_any_mutation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            brain = NativeBrain(toy_graph(Path(raw)))
            before = {name: getattr(brain, name).copy() for name in STATE_ARRAYS}
            scalar_before = (brain.cursor, brain.total_spikes, brain.sim_ms)
            invalid_inputs = [
                (np.zeros(brain.n, dtype=np.float64), 5.0),
                (np.zeros(brain.n - 1, dtype=np.float32), 5.0),
                (np.full(brain.n, np.nan, dtype=np.float32), 5.0),
                (np.zeros(brain.n, dtype=np.float32), 5.05),
            ]
            for current, duration in invalid_inputs:
                with self.subTest(dtype=current.dtype, shape=current.shape, duration=duration):
                    with self.assertRaises((TypeError, ValueError)):
                        step_with_current(brain, current, duration)
                    for name, value in before.items():
                        np.testing.assert_array_equal(getattr(brain, name), value, err_msg=name)
                    self.assertEqual((brain.cursor, brain.total_spikes, brain.sim_ms), scalar_before)

    def test_teacher_and_kc_are_both_required_and_order_is_causal(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            graph = toy_graph(Path(raw))
            cue_then_teacher = NativeBrain(graph)
            first = self.make_rule(cue_then_teacher)
            counts = np.zeros(cue_then_teacher.n, dtype=np.int32)
            counts[0] = 3
            first.update(counts, 100.0)
            np.testing.assert_array_equal(first.current_weights, first.base_weights)
            self.assertEqual(first.trace[0], 3.0)
            counts.fill(0)
            counts[2] = 2
            first.update(counts, 100.0)
            self.assertLess(first.current_weights[0], first.base_weights[0])
            self.assertEqual(first.current_weights[1], first.base_weights[1])

            teacher_then_cue = NativeBrain(graph)
            second = self.make_rule(teacher_then_cue)
            counts.fill(0)
            counts[2] = 2
            second.update(counts, 100.0)
            np.testing.assert_array_equal(second.current_weights, second.base_weights)
            counts.fill(0)
            counts[0] = 3
            second.update(counts, 100.0)
            np.testing.assert_array_equal(second.current_weights, second.base_weights)
            self.assertGreater(first.trace[0], 0.0)
            self.assertGreater(second.trace[0], first.trace[0])

    def test_only_declared_edges_change_and_disabled_rule_freezes_weights(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            graph = toy_graph(Path(raw))
            brain = NativeBrain(graph)
            before = brain.weight.copy()
            rule = self.make_rule(brain)
            counts = np.zeros(brain.n, dtype=np.int32)
            counts[[0, 1, 2]] = [2, 1, 3]
            event = rule.update(counts, 20.0)
            self.assertEqual(event["changed_edge_count"], 2)
            self.assertEqual(brain.weight[2], before[2])
            self.assertLess(brain.weight[0], before[0])
            self.assertLess(brain.weight[1], before[1])

            disabled_brain = NativeBrain(graph)
            disabled_before = disabled_brain.weight.copy()
            disabled = self.make_rule(disabled_brain, enabled=False)
            disabled.update(counts, 20.0)
            np.testing.assert_array_equal(disabled_brain.weight, disabled_before)
            self.assertGreater(float(disabled.trace.sum()), 0.0)
            self.assertEqual(disabled.teacher_spikes_observed, 3)

    def test_invalid_observation_does_not_mutate_trace_or_weights(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            brain = NativeBrain(toy_graph(Path(raw)))
            rule = self.make_rule(brain)
            before_weights = brain.weight.copy()
            before_trace = rule.trace.copy()
            invalid = np.zeros(brain.n, dtype=np.int32)
            invalid[0] = -1
            with self.assertRaisesRegex(ValueError, "nonnegative"):
                rule.update(invalid, 20.0)
            np.testing.assert_array_equal(brain.weight, before_weights)
            np.testing.assert_array_equal(rule.trace, before_trace)
            self.assertEqual(rule.update_count, 0)

            valid = np.zeros(brain.n, dtype=np.int32)
            with self.assertRaisesRegex(ValueError, "duration_ms"):
                rule.update(valid, float("nan"))
            np.testing.assert_array_equal(brain.weight, before_weights)
            np.testing.assert_array_equal(rule.trace, before_trace)
            self.assertEqual(rule.update_count, 0)

    def test_trace_decay_uses_declared_500ms_model_parameter(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            brain = NativeBrain(toy_graph(Path(raw)))
            rule = self.make_rule(brain)
            counts = np.zeros(brain.n, dtype=np.int32)
            counts[0] = 4
            rule.update(counts, 10.0)
            counts.fill(0)
            rule.update(counts, ELIGIBILITY_TAU_MS)
            self.assertAlmostEqual(rule.trace[0], 4.0 * np.exp(-1.0), places=12)

    def test_persistence_roundtrip_and_corruption_fail_before_mutation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            directory = Path(raw)
            graph = toy_graph(directory)
            source = NativeBrain(graph)
            rule = self.make_rule(source)
            counts = np.zeros(source.n, dtype=np.int32)
            counts[[0, 2]] = [5, 2]
            rule.update(counts, 50.0)
            saved_path = rule.export_state(directory / "plasticity.npz")

            restored_brain = NativeBrain(graph)
            restored = CandidateEligibilityPlasticity.import_state(restored_brain, saved_path)
            np.testing.assert_array_equal(restored.current_weights, rule.current_weights)
            np.testing.assert_array_equal(restored.trace, rule.trace)
            self.assertEqual(restored.state()["graph_identity"]["teacher_root_id"], 2001)

            with np.load(saved_path, allow_pickle=False) as saved:
                payload = {name: saved[name] for name in saved.files}
            payload["current_weights"] = payload["current_weights"].copy()
            payload["current_weights"][0] *= np.float32(0.5)
            corrupt = directory / "corrupt.npz"
            np.savez(corrupt, **payload)
            target = NativeBrain(graph)
            target_before = target.weight.copy()
            with self.assertRaisesRegex(ValueError, "checksum"):
                CandidateEligibilityPlasticity.import_state(target, corrupt)
            np.testing.assert_array_equal(target.weight, target_before)

            mismatched = NativeBrain(graph)
            mismatched.weight[0] += np.float32(1.0)
            mismatched_before = mismatched.weight.copy()
            with self.assertRaisesRegex(ValueError, "identity|base weights"):
                CandidateEligibilityPlasticity.import_state(mismatched, saved_path)
            np.testing.assert_array_equal(mismatched.weight, mismatched_before)

            with np.load(saved_path, allow_pickle=False) as saved:
                metadata = json.loads(str(saved["metadata"].item()))
            self.assertEqual(metadata["config"]["eligibility_tau_ms"], 500.0)
            self.assertEqual(metadata["rule_inputs"], "observed spike counts only; no cue, desired response, target, reward, or action")

    def test_checksum_consistent_malformed_shape_fails_before_weight_mutation(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-conditioning-") as raw:
            directory = Path(raw)
            graph = toy_graph(directory)
            source = NativeBrain(graph)
            rule = self.make_rule(source)
            saved_path = rule.export_state(directory / "plasticity.npz")
            with np.load(saved_path, allow_pickle=False) as saved:
                payload = {name: saved[name] for name in saved.files}
            malformed_trace = payload["eligibility_trace"].reshape(-1, 1)
            metadata = json.loads(str(payload["metadata"].item()))
            metadata["arrays"]["eligibility_trace"] = _array_spec(malformed_trace)
            payload["eligibility_trace"] = malformed_trace
            payload["metadata"] = np.asarray(json.dumps(metadata, sort_keys=True, separators=(",", ":")))
            malformed = directory / "malformed-shape.npz"
            np.savez(malformed, **payload)

            target = NativeBrain(graph)
            target_before = target.weight.copy()
            with self.assertRaisesRegex(ValueError, "one-dimensional"):
                CandidateEligibilityPlasticity.import_state(target, malformed)
            np.testing.assert_array_equal(target.weight, target_before)


if __name__ == "__main__":
    unittest.main()
