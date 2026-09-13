from __future__ import annotations

import copy
import json
from pathlib import Path
import unittest

import numpy as np

from scripts.probe_cue_ignition import CODE_CUE, CODE_TEACHER, schedule, summarize, windows

PLAN = Path(__file__).resolve().parents[1] / "benchmarks/cue-ignition.json"


class CueIgnitionProtocolTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text())

    def test_every_condition_has_a_quiet_second_before_the_late_window(self):
        win = windows(self.plan)
        dt = self.plan["step_ms"]
        for arm in self.plan["conditions"]:
            codes = schedule(self.plan, arm)
            self.assertEqual(len(codes), win["post_late"][1])
            last_input = np.flatnonzero(codes)[-1] if np.any(codes) else -1
            self.assertGreaterEqual((win["post_late"][0] - last_input - 1) * dt, 1000)

    def test_condition_names_unique_and_inputs_match_declaration(self):
        names = [arm["name"] for arm in self.plan["conditions"]]
        self.assertEqual(len(names), len(set(names)))
        codes = schedule(self.plan, self.plan["conditions"][0])
        self.assertFalse(np.any(codes))
        teacher = schedule(self.plan, {"cue_cells": 0, "teacher_pulses": True})
        self.assertEqual(np.count_nonzero(teacher & CODE_TEACHER), 16)
        self.assertFalse(np.any(teacher & CODE_CUE))
        cue = schedule(self.plan, {"cue_cells": 32, "teacher_pulses": False})
        self.assertEqual(np.count_nonzero(cue & CODE_CUE), 200)

    def test_misaligned_or_overlapping_events_are_rejected(self):
        plan = copy.deepcopy(self.plan)
        plan["teacher_starts_after_onset_ms"] = [203]
        with self.assertRaises(ValueError):
            schedule(plan, {"cue_cells": 0, "teacher_pulses": True})
        plan = copy.deepcopy(self.plan)
        plan["poststimulus_ms"] = 1000
        with self.assertRaises(ValueError):
            windows(plan)

    def test_window_summary_counts_only_its_bins(self):
        counts = np.zeros((6, 4), dtype=np.int32)
        counts[2] = [1, 0, 3, 5]
        counts[5] = [9, 9, 9, 9]
        totals = np.array([0, 0, 40, 0, 0, 100])
        s = summarize(counts, totals, teacher_col=2, mbon_col=3, kc_cols=slice(0, 2), window=(1, 4), dt=5)
        self.assertEqual(s["graph_spikes"], 40)
        self.assertEqual(s["teacher_spikes"], 3)
        self.assertEqual(s["mbon_spikes"], 5)
        self.assertEqual(s["eligible_kc_cells_ever_active"], 1)
        self.assertEqual(s["duration_ms"], 15)


if __name__ == "__main__":
    unittest.main()
