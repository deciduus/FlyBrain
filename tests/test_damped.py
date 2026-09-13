from __future__ import annotations

from pathlib import Path
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".runtime/brain/source"
GRAPH = SOURCE / "outputs/doom/malecns_v1/graph.npz"
DLL = SOURCE / "outputs/doom/libneural.dll"
DAMPED = ROOT / ".runtime/brain/flybrain-native/libneural_damped.dll"

STATE = ("v", "g", "refractory", "drive", "previous_drive", "queue", "queue_count", "counts", "active",
         "active_flag", "nactive", "last")


@unittest.skipUnless(GRAPH.is_file() and DLL.is_file() and DAMPED.is_file(), "brain runtime and damped kernel required")
class DampedKernelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from flybrain.brain_probe import import_native_brain
        cls.NativeBrain = import_native_brain(SOURCE, DLL)

    def _currents(self, brain, seed=3, frames=8, cells=200, amplitude=15.0):
        rng = np.random.default_rng(seed)
        chosen = rng.choice(brain.n, cells, replace=False)
        result = []
        for _ in range(frames):
            current = np.zeros(brain.n, dtype=np.float32)
            current[chosen] = amplitude
            result.append(current)
        return result

    def test_inert_damping_reproduces_pinned_kernel_exactly(self):
        from flybrain.conditioning import step_with_current
        from flybrain.damped import Damping
        reference, damped_brain = self.NativeBrain(GRAPH), self.NativeBrain(GRAPH)
        damping = Damping(damped_brain, depress_factor=1.0, tau_rec_ms=1006.0, adapt_b=0.0)
        total = 0
        for current in self._currents(reference):
            expected, _ = step_with_current(reference, current, 5.0)
            actual, _ = damping.step_with_current(current, 5.0)
            np.testing.assert_array_equal(actual, expected)
            total += int(expected.sum())
        self.assertGreater(total, 0)
        for name in STATE:
            np.testing.assert_array_equal(getattr(damped_brain, name), getattr(reference, name), err_msg=name)
        self.assertEqual((reference.cursor, reference.sim_ms, reference.total_spikes),
                         (damped_brain.cursor, damped_brain.sim_ms, damped_brain.total_spikes))
        self.assertTrue(np.all(damping.resource == 1.0))
        self.assertTrue(np.all(damping.adapt == 0.0))

    def test_depression_reduces_spread_and_recovers(self):
        from flybrain.conditioning import step_with_current
        from flybrain.damped import Damping
        reference, damped_brain = self.NativeBrain(GRAPH), self.NativeBrain(GRAPH)
        damping = Damping(damped_brain)
        currents = self._currents(reference, frames=20)
        expected_total = actual_total = 0
        for current in currents:
            expected_total += int(step_with_current(reference, current, 5.0)[0].sum())
            actual_total += int(damping.step_with_current(current, 5.0)[0].sum())
        self.assertLess(actual_total, expected_total)
        delivered = np.flatnonzero(damping.resource_time > 0)
        self.assertGreater(len(delivered), 0)
        self.assertTrue(np.all(damping.resource[delivered] < 1.0))
        self.assertTrue(np.all(damping.resource > 0.0))
        self.assertTrue(np.all(damping.resource[damping.resource_time == 0] == 1.0))

    def test_gap_coupling_loads_and_pulls(self):
        from flybrain.damped import Damping
        brain = self.NativeBrain(GRAPH)
        damping = Damping(brain, depress_factor=1.0, adapt_b=0.0)
        # Two cells with no synapse between them: drive one, couple the other to it.
        rng = np.random.default_rng(5)
        a, b = (int(x) for x in rng.choice(brain.n, 2, replace=False))
        damping.set_gap_junctions(np.array([a, b]), np.array([b, a]), np.array([0.05, 0.05]))
        current = np.zeros(brain.n, dtype=np.float32)
        current[a] = 6.0  # below threshold: a depolarizes, b should follow it upward
        damping.step_with_current(current, 50.0)
        self.assertGreater(float(brain.v[b]), -52.0 + 0.05)
        self.assertLess(float(brain.v[a]), -52.0 + 6.0)  # loaded by b, below its isolated asymptote
        with self.assertRaises(ValueError):
            damping.set_gap_junctions(np.array([a]), np.array([a]), np.array([0.05]))
        with self.assertRaises(ValueError):
            damping.set_gap_junctions(np.array([a]), np.array([b]), np.array([1.5]))

    def test_parameter_validation(self):
        from flybrain.damped import Damping
        brain = self.NativeBrain(GRAPH)
        with self.assertRaises(ValueError):
            Damping(brain, depress_factor=1.5)
        with self.assertRaises(ValueError):
            Damping(brain, adapt_b=1.0, tau_adapt_ms=20.0)
        damping = Damping(brain)
        with self.assertRaises(ValueError):
            damping.step_with_current(np.zeros(brain.n, dtype=np.float64), 5.0)
        with self.assertRaises(ValueError):
            damping.step_with_current(np.zeros(brain.n, dtype=np.float32), 5.03)


if __name__ == "__main__":
    unittest.main()
