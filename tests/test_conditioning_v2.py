from __future__ import annotations

import json
from pathlib import Path
import unittest

import numpy as np

from scripts.run_conditioning_probe_v2 import trial_layout

PLAN = Path(__file__).resolve().parents[1] / "benchmarks/conditioning-probe-v2.json"


class OdorConditioningLayoutTests(unittest.TestCase):
    def test_arms_are_matched_and_temporally_separated(self):
        plan = json.loads(PLAN.read_text())
        layouts = {a["name"]: trial_layout(plan, a) for a in plan["conditions"]}
        dt = plan["step_ms"]
        onset = (plan["trial_lead_ms"] + plan["odor_onset_ms"]) // dt
        offset = onset + plan["odor_duration_ms"] // dt
        np.testing.assert_array_equal(layouts["forward"]["teacher"], layouts["frozen"]["teacher"])
        for name in ("forward", "frozen", "backward", "unpaired"):
            self.assertEqual(layouts[name]["teacher"].sum(), 16)
        self.assertFalse(layouts["no_teacher_current"]["teacher"].any())
        self.assertTrue(layouts["forward"]["teacher"][onset:offset].any())
        self.assertFalse(layouts["backward"]["teacher"][onset - 90:].any())  # last pulse ends 480 ms before onset
        self.assertFalse(layouts["unpaired"]["teacher"][:offset + 100].any())

    def test_handler_block_layout(self):
        plan = json.loads((PLAN.parent / "conditioning-probe-v4.json").read_text())
        layouts = {a["name"]: trial_layout(plan, a) for a in plan["conditions"]}
        dt = plan["step_ms"]
        onset = (plan["trial_lead_ms"] + plan["odor_onset_ms"]) // dt
        self.assertEqual(layouts["forward"]["teacher"].sum(), 100)  # 5 x 100 ms
        self.assertTrue(layouts["forward"]["teacher"][onset])
        self.assertTrue(layouts["backward"]["teacher"][onset - 240])
        self.assertFalse(layouts["backward"]["teacher"][onset - 240 + 116:].any())
        self.assertFalse(layouts["unpaired"]["teacher"][onset - 1200:].any())

    def test_pulse_outside_trial_is_rejected(self):
        plan = json.loads(PLAN.read_text())
        with self.assertRaises(ValueError):
            trial_layout(plan, {"teacher_starts_after_onset_ms": [5000]})


if __name__ == "__main__":
    unittest.main()
