from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

from flybrain.timing_plasticity import timing_kernel

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".runtime/brain/source"
GRAPH = SOURCE / "outputs/doom/malecns_v1/graph.npz"
DLL = SOURCE / "outputs/doom/libneural.dll"


class TimingKernelTests(unittest.TestCase):
    def test_kernel_matches_measured_shape(self):
        self.assertAlmostEqual(float(timing_kernel(np.array([0.0]))[0]), -1.0)
        self.assertGreater(float(timing_kernel(np.array([-1200.0]))[0]), 1.5)
        self.assertLess(float(timing_kernel(np.array([500.0]))[0]), -0.5)
        self.assertAlmostEqual(float(timing_kernel(np.array([7000.0]))[0]), 0.0)
        self.assertAlmostEqual(float(timing_kernel(np.array([-7000.0]))[0]), 0.0)
        # Monotone between measured points: potentiation side peaks at -1.2 s, zero crossing near -0.6 s.
        self.assertGreater(float(timing_kernel(np.array([-900.0]))[0]), 0.0)
        self.assertLess(float(timing_kernel(np.array([-300.0]))[0]), 0.0)


@unittest.skipUnless(GRAPH.is_file() and DLL.is_file(), "brain runtime required")
class TimingRuleOnGraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from flybrain.brain_probe import import_native_brain
        cls.NativeBrain = import_native_brain(SOURCE, DLL)

    def _rule(self, enabled=True):
        from flybrain.timing_plasticity import MeasuredTimingPlasticity
        brain = self.NativeBrain(GRAPH)
        # First few edges of neuron 0 that are positive, as a synthetic eligible set.
        pre = 0
        edges = np.arange(brain.ptr[pre], brain.ptr[pre + 1])[:4]
        edges = edges[brain.weight[edges] > 0]
        if len(edges) == 0:
            self.skipTest("neuron 0 has no positive edges")
        teacher = int(brain.post[edges[0]])
        rule = MeasuredTimingPlasticity(brain, edges, np.full(len(edges), pre), teacher, enabled=enabled)
        return brain, rule, edges, pre, teacher

    def _counts(self, brain, spikes):
        counts = np.zeros(brain.n, dtype=np.int32)
        for index, value in spikes.items():
            counts[index] = value
        return counts

    def test_teacher_after_kc_depresses_and_before_potentiates(self):
        brain, rule, edges, pre, teacher = self._rule()
        rule.update(self._counts(brain, {pre: 1}), 5.0)      # KC spike
        for _ in range(9):
            rule.update(self._counts(brain, {}), 5.0)
        rule.update(self._counts(brain, {teacher: 1}), 5.0)  # teacher 50 ms later: ISI +50 ms -> depression
        self.assertTrue(np.all(rule.current_weights < rule.base_weights))
        brain2, rule2, edges2, pre2, teacher2 = self._rule()
        rule2.update(self._counts(brain2, {teacher2: 1}), 5.0)
        for _ in range(239):
            rule2.update(self._counts(brain2, {}), 5.0)
        rule2.update(self._counts(brain2, {pre2: 1}), 5.0)   # KC 1.2 s after teacher: ISI -1.2 s -> potentiation
        self.assertTrue(np.all(rule2.current_weights > rule2.base_weights))
        self.assertTrue(np.array_equal(brain2.weight[edges2], rule2.current_weights))

    def test_disabled_rule_changes_nothing_and_window_expires(self):
        brain, rule, edges, pre, teacher = self._rule(enabled=False)
        rule.update(self._counts(brain, {pre: 1, teacher: 1}), 5.0)
        self.assertTrue(np.array_equal(rule.current_weights, rule.base_weights))
        brain, rule, edges, pre, teacher = self._rule()
        rule.update(self._counts(brain, {pre: 1}), 5.0)
        for _ in range(1300):
            rule.update(self._counts(brain, {}), 5.0)       # 6.5 s of silence
        rule.update(self._counts(brain, {teacher: 1}), 5.0)
        self.assertTrue(np.array_equal(rule.current_weights, rule.base_weights))


if __name__ == "__main__":
    unittest.main()
