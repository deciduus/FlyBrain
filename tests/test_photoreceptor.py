import json
import math
import unittest
from pathlib import Path

import numpy as np

from flybrain.photoreceptor import (
    BACKGROUND_LOG10, CONTRAST_GAIN_MV, CURRENT_PER_MV, LUMINANCE_FLOOR, STEADY_DEPOLARIZATION_MV,
    TIME_TO_PEAK_MS, VOLTAGE_MAX_MV, PhotoreceptorTransduction, SourceEncoderDrive,
    background_parameters, current_for_depolarization, lognormal_kernel, pattern_luminance, ray_azimuth_deg,
)


ROOT = Path(__file__).resolve().parents[1]


class ConstantTests(unittest.TestCase):
    def test_benchmark_declares_the_module_constants(self):
        plan = json.loads((ROOT / "benchmarks/photoreceptor.json").read_text(encoding="utf-8"))
        block = plan["photoreceptor"]
        self.assertEqual(block["background_log10"], BACKGROUND_LOG10.tolist())
        self.assertEqual(block["contrast_gain_mv"]["values"], CONTRAST_GAIN_MV.tolist())
        self.assertEqual(block["time_to_peak_ms"]["values"], TIME_TO_PEAK_MS.tolist())
        self.assertEqual(block["steady_depolarization_mv"]["values"], STEADY_DEPOLARIZATION_MV.tolist())
        self.assertEqual(block["voltage_clip_mv"][1], VOLTAGE_MAX_MV)
        self.assertEqual(plan["comparison"]["lamina_bias"], 12.0)

    def test_background_parameters_interpolate_and_clamp(self):
        p = background_parameters(np.array([0.0, 1e-4, 1e-2, 1.0, 1.0]))
        self.assertAlmostEqual(p["log10"][0], math.log10(LUMINANCE_FLOOR))
        self.assertAlmostEqual(p["gain_mv"][0], 3.0)
        self.assertAlmostEqual(p["steady_mv"][0], 2.0)
        self.assertAlmostEqual(p["gain_mv"][2], 15.0, places=1)
        self.assertAlmostEqual(p["time_to_peak_ms"][3], 21.0, places=1)
        self.assertAlmostEqual(p["steady_mv"][3], 30.0, places=1)
        self.assertTrue(np.all(np.diff(p["gain_mv"]) >= 0))
        with self.assertRaises(ValueError):
            background_parameters(np.array([-1.0]))

    def test_lognormal_kernel_has_unit_area_and_peaks_at_time_to_peak(self):
        taps = np.arange(1, 151, dtype=np.float64)
        k = lognormal_kernel(np.array([21.0, 33.0]), np.array([0.29, 0.42]), taps)
        self.assertEqual(k.shape, (2, 150))
        np.testing.assert_allclose(k.sum(axis=1), [1.0, 1.0])
        self.assertEqual(int(taps[k[0].argmax()]), 21)
        self.assertEqual(int(taps[k[1].argmax()]), 33)
        self.assertGreater(k[0].max(), k[1].max())  # brighter background: narrower, taller
        self.assertLess(k[0, 99:].sum(), 0.01)  # back to baseline within 100 ms (Fig. 6G)
        with self.assertRaises(ValueError):
            lognormal_kernel(np.array([0.0]), np.array([0.3]), taps)

    def test_current_conversion_is_one_unit_per_mv_clipped_at_zero(self):
        self.assertEqual(CURRENT_PER_MV, 1.0)
        np.testing.assert_allclose(current_for_depolarization(np.array([-5.0, 0.0, 30.0, 75.0])), [0.0, 0.0, 30.0, 75.0])
        with self.assertRaises(ValueError):
            current_for_depolarization(np.array([np.nan]))


class TransductionTests(unittest.TestCase):
    def test_dark_rest_and_adapted_bright_steady_state(self):
        cells = PhotoreceptorTransduction(4)
        dark = cells.step(np.zeros(4))
        np.testing.assert_allclose(dark, 2.0)  # BG-4 constants apply below the floor
        for _ in range(400):  # 2 s at full field: background fully adapted
            v = cells.step(np.ones(4))
        np.testing.assert_allclose(v, 30.0, atol=0.05)
        self.assertAlmostEqual(cells.state()["mean_background"], 1.0, places=4)
        self.assertEqual(cells.elapsed_ms, 401 * 5.0)

    def test_step_from_dark_gives_a_transient_above_the_steady_state_then_adapts(self):
        cells = PhotoreceptorTransduction(1)
        for _ in range(20):
            cells.step(np.zeros(1))
        trace = np.array([cells.step(np.ones(1))[0] for _ in range(200)])
        peak_bin = int(trace.argmax())
        self.assertGreater(trace.max(), 45.0)
        self.assertLessEqual(trace.max(), VOLTAGE_MAX_MV)
        self.assertLess(peak_bin * 5, 100)  # peak within 100 ms of onset
        self.assertLess(trace[-1], trace.max() * 0.75)  # adapted well below the peak
        self.assertAlmostEqual(trace[-1], 30.0, delta=1.0)
        self.assertTrue(np.all(np.diff(trace[peak_bin + 10:]) <= 1e-6))  # monotone decay after the peak

    def test_offset_from_bright_falls_toward_dark_without_negative_current(self):
        cells = PhotoreceptorTransduction(1)
        for _ in range(300):
            cells.step(np.ones(1))
        after = np.array([cells.current(np.zeros(1))[0] for _ in range(200)])
        self.assertTrue(np.all(after >= 0.0))
        self.assertLess(after[5], 30.0)  # hyperpolarizing transient pulls below the adapted level
        # The log-contrast floor keeps the clipped voltage at or below the dark rest for
        # more than a second after a bright field; only the bound is asserted.
        self.assertLessEqual(after[-1], 2.0)

    def test_response_scales_with_background_gain(self):
        dim = PhotoreceptorTransduction(1, initial_luminance=1e-3)
        bright = PhotoreceptorTransduction(1, initial_luminance=1.0)
        for _ in range(100):
            dim.step(np.full(1, 1e-3))
            bright.step(np.ones(1))
        dim_peak = max(dim.step(np.full(1, 2e-3))[0] - 9.0 for _ in range(20))
        bright_peak = max(bright.step(np.full(1, 1.0))[0] - 30.0 for _ in range(20))
        self.assertGreater(dim_peak, 0.0)
        self.assertAlmostEqual(bright_peak, 0.0, places=6)
        bright_up = PhotoreceptorTransduction(1, initial_luminance=0.5)
        for _ in range(100):
            bright_up.step(np.full(1, 0.5))
        step_up = max(bright_up.step(np.ones(1))[0] for _ in range(20))
        self.assertGreater(step_up, 30.0)

    def test_validation(self):
        cells = PhotoreceptorTransduction(3)
        for bad in (np.ones(2), np.array([0.0, 2.0, 0.0]), np.array([0.0, np.nan, 0.0]), np.array([-0.1, 0.0, 0.0])):
            with self.assertRaises(ValueError):
                cells.step(bad)
        with self.assertRaises(ValueError):
            PhotoreceptorTransduction(0)
        with self.assertRaises(ValueError):
            PhotoreceptorTransduction(3, step_ms=2.5)


class SourceEncoderTests(unittest.TestCase):
    def test_reproduces_the_pinned_low_pass_and_saturating_drive(self):
        drive = SourceEncoderDrive(2)
        first = drive.current(np.array([1.0, 0.0]))
        alpha = 1.0 - math.exp(-5.0 / 10.0)
        self.assertAlmostEqual(first[0], 30.0 * alpha / (0.02 + alpha), places=5)
        self.assertEqual(first[1], 0.0)
        for _ in range(200):
            last = drive.current(np.array([1.0, 0.0]))
        self.assertAlmostEqual(last[0], 30.0 / 1.02, places=4)
        self.assertLess(drive.current(np.zeros(2))[0], last[0])


class PatternTests(unittest.TestCase):
    def test_ray_azimuth_sign_convention(self):
        rays = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, -1.0, 0.0], [-1.0, 0.0, 0.0]])
        np.testing.assert_allclose(ray_azimuth_deg(rays), [0.0, 90.0, -90.0, 180.0])

    def test_step_and_square_wave(self):
        az = np.zeros(3)
        step = {"kind": "whole_field_step"}
        np.testing.assert_array_equal(pattern_luminance(step, az, 0.0, 1000.0), 1.0)
        np.testing.assert_array_equal(pattern_luminance(step, az, 1000.0, 1000.0), 0.0)
        np.testing.assert_array_equal(pattern_luminance(step, az, -5.0, 1000.0), 0.0)
        flicker = {"kind": "whole_field_square_wave", "frequency_hz": 5.0}
        self.assertEqual(pattern_luminance(flicker, az, 0.0, 1000.0)[0], 1.0)
        self.assertEqual(pattern_luminance(flicker, az, 95.0, 1000.0)[0], 1.0)
        self.assertEqual(pattern_luminance(flicker, az, 100.0, 1000.0)[0], 0.0)
        self.assertEqual(pattern_luminance(flicker, az, 200.0, 1000.0)[0], 1.0)

    def test_azimuth_bar_moves_from_start_to_end(self):
        az = np.array([-120.0, -80.0, -30.0, 0.0, 25.0, 80.0])
        bar = {"kind": "azimuth_bar", "bar_width_deg": 60.0, "start_deg": -90.0, "end_deg": 90.0}
        np.testing.assert_array_equal(pattern_luminance(bar, az, 0.0, 1000.0), [1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        np.testing.assert_array_equal(pattern_luminance(bar, az, 500.0, 1000.0), [0.0, 0.0, 1.0, 1.0, 0.0, 0.0])
        np.testing.assert_array_equal(pattern_luminance(bar, az, 999.0, 1000.0), [0.0, 0.0, 0.0, 0.0, 0.0, 1.0])
        with self.assertRaises(ValueError):
            pattern_luminance({"kind": "unknown"}, az, 0.0, 1000.0)


if __name__ == "__main__":
    unittest.main()
