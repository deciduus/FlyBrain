"""Unit tests for the pure helpers of scripts/record_showcase.py (no brain, body or output)."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "record_showcase.py"


def _load():
    spec = importlib.util.spec_from_file_location("record_showcase", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


showcase = _load()


class ResponderFractionTests(unittest.TestCase):
    def test_counts_cells_with_any_spike_per_whole_window(self):
        counts = np.zeros((5, 4), dtype=np.int16)
        counts[0, 0] = 2          # window 0: cell 0
        counts[1, 1] = 1          # window 0: cell 1
        counts[3, 2] = 1          # window 1: cell 2
        counts[4, 3] = 1          # trailing partial window, ignored
        fractions = showcase.responder_fraction(counts, 2)
        np.testing.assert_allclose(fractions, [0.5, 0.25])

    def test_short_series_and_invalid_shapes(self):
        self.assertEqual(showcase.responder_fraction(np.zeros((1, 3)), 2).size, 0)
        with self.assertRaises(ValueError):
            showcase.responder_fraction(np.zeros(3), 1)
        with self.assertRaises(ValueError):
            showcase.responder_fraction(np.zeros((3, 3)), 0)


class TracePointsTests(unittest.TestCase):
    def test_points_span_fixed_axis_and_clip_to_box(self):
        box = (100, 10, 300, 110)
        values = np.asarray([0.0, 5.0, 10.0, 20.0])
        points = showcase.trace_points(values, 4, box, total_bins=4, y_max=10.0)
        self.assertEqual(len(points), 4)
        self.assertEqual(points[0], (100.0, 110.0))                  # zero sits on the baseline
        self.assertAlmostEqual(points[1][1], 60.0)                   # half of y_max is mid-box
        self.assertEqual(points[3], (300.0, 10.0))                   # over-range value clips to the top
        partial = showcase.trace_points(values, 2, box, total_bins=4, y_max=10.0)
        self.assertEqual(len(partial), 2)
        self.assertEqual(partial[-1][0], points[1][0])               # the x axis does not rescale as the trace grows

    def test_empty_and_degenerate_inputs(self):
        self.assertEqual(showcase.trace_points(np.asarray([1.0]), 0, (0, 0, 10, 10), 5, 1.0), [])
        with self.assertRaises(ValueError):
            showcase.trace_points(np.asarray([1.0]), 1, (10, 0, 0, 10), 5, 1.0)
        flat = showcase.trace_points(np.asarray([0.0, 0.0]), 2, (0, 0, 10, 10), 2, y_max=0.0)
        self.assertEqual([p[1] for p in flat], [10.0, 10.0])


class HeadingTests(unittest.TestCase):
    def test_yaw_of_rotation_about_z(self):
        for angle in (0.0, 0.5, -1.2, 3.0):
            c, s = math.cos(angle), math.sin(angle)
            xmat = np.asarray([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]).ravel()
            self.assertAlmostEqual(showcase.heading_from_xmat(xmat), angle, places=12)


if __name__ == "__main__":
    unittest.main()
