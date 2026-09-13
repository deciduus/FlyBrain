from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

import numpy as np

from scripts.run_conditioning_probe import cue_partition, schedule

PLAN = Path(__file__).resolve().parents[1] / "benchmarks/conditioning-probe.json"


class ConditioningProtocolTests(unittest.TestCase):
    def test_matched_interventions_and_temporal_separation(self):
        plan = json.loads(PLAN.read_text())
        codes = {x["name"]: schedule(plan, x) for x in plan["conditions"]}
        np.testing.assert_array_equal(codes["forward"], codes["frozen"])
        for name in ("forward", "frozen", "backward", "unpaired"):
            self.assertEqual(np.count_nonzero(codes[name] & 1), 200)
            self.assertEqual(np.count_nonzero(codes[name] & 2), 16)
        self.assertFalse(np.any(codes["no_teacher_current"] & 2))
        backward_cue = np.flatnonzero(codes["backward"] & 1)[0] * 5
        backward_teacher_end = (np.flatnonzero(codes["backward"] & 2)[-1] + 1) * 5
        self.assertEqual(backward_cue - backward_teacher_end, 500)
        unpaired_gap = (np.flatnonzero(codes["unpaired"] & 2)[0] -
                        np.flatnonzero(codes["unpaired"] & 1)[-1] - 1) * 5
        self.assertEqual(unpaired_gap, 3000)

    def test_bad_events_are_rejected_instead_of_rounded_or_truncated(self):
        plan = json.loads(PLAN.read_text())
        arm = copy.deepcopy(plan["conditions"][0])
        for pulse in (201, 7995, -5):
            arm["teacher_starts_ms"] = [pulse]
            with self.assertRaises(ValueError):
                schedule(plan, arm)

    def test_untrained_cue_and_overlap_control_are_predeclared(self):
        pool = np.arange(792)
        cues = cue_partition(pool, 32, 0)
        reverse = cue_partition(pool[::-1], 32, 0)
        for key in cues:
            self.assertEqual(len(np.unique(cues[key])), 32)
            np.testing.assert_array_equal(cues[key], reverse[key])
        self.assertEqual(len(np.intersect1d(cues["A"], cues["B"])), 0)
        self.assertEqual(len(np.intersect1d(cues["A"], cues["C"])), 16)
        self.assertEqual(len(np.intersect1d(cues["B"], cues["C"])), 0)


if __name__ == "__main__":
    unittest.main()
