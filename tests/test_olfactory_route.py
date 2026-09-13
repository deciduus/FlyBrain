from __future__ import annotations

import json
from pathlib import Path
import unittest

import numpy as np

from scripts.probe_cue_ignition import windows
from scripts.probe_olfactory_route import isolated_rate_hz, schedule

PLAN = Path(__file__).resolve().parents[1] / "benchmarks/olfactory-route.json"


class OlfactoryRouteProtocolTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text())

    def test_isolated_rate_matches_declared_source_range(self):
        self.assertEqual(isolated_rate_hz(7.0), 0.0)
        self.assertAlmostEqual(isolated_rate_hz(10.0), 38.0, delta=1.0)
        self.assertAlmostEqual(isolated_rate_hz(15.0), 68.0, delta=1.0)
        self.assertAlmostEqual(isolated_rate_hz(30.0), 133.0, delta=2.0)
        rate = isolated_rate_hz(self.plan["stimulus_current"])
        self.assertTrue(10.0 <= rate <= 200.0)

    def test_schedule_has_quiet_second_before_late_window(self):
        win = windows(self.plan)
        codes = schedule(self.plan, True)
        self.assertEqual(len(codes), win["post_late"][1])
        self.assertEqual(np.count_nonzero(codes), self.plan["stimulus_ms"] // self.plan["step_ms"])
        last = np.flatnonzero(codes)[-1]
        self.assertGreaterEqual((win["post_late"][0] - last - 1) * self.plan["step_ms"], 1000)
        self.assertFalse(np.any(schedule(self.plan, False)))

    def test_misaligned_events_rejected(self):
        plan = dict(self.plan, stimulus_ms=1003)
        with self.assertRaises(ValueError):
            schedule(plan, True)


if __name__ == "__main__":
    unittest.main()
