from __future__ import annotations

import copy
import importlib.util
import json
import math
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "calibrate_body_motor", ROOT / "scripts" / "calibrate_body_motor.py"
)
assert SPEC and SPEC.loader
calibration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calibration)


def plan() -> dict:
    return json.loads((ROOT / "benchmarks" / "motor-calibration.json").read_text(encoding="utf-8"))


class MotorCalibrationPlanTests(unittest.TestCase):
    def test_predeclared_plan_normalizes_and_preserves_side_semantics(self):
        resolved = calibration.validate_plan(plan())
        self.assertEqual(resolved["physics_timestep_s"], 1e-4)
        self.assertEqual(
            {item["id"]: item["drive"] for item in resolved["cases"]},
            {
                "zero": [0.0, 0.0],
                "straight": [1.0, 1.0],
                "left_side_stronger": [1.0, 0.5],
                "right_side_stronger": [0.5, 1.0],
            },
        )
        self.assertIn("lf/lm/lh", resolved["research"]["drive_semantics"])

    def test_invalid_or_target_dependent_plans_fail_before_simulation(self):
        mutations = []
        invalid = plan(); invalid["physics_timestep_s"] = 0.001; mutations.append(invalid)
        invalid = plan(); invalid["cases"][2]["drive"] = [0.5, 1.0]; mutations.append(invalid)
        invalid = plan(); invalid["cases"][0]["drive"] = [True, 0]; mutations.append(invalid)
        invalid = plan(); invalid["cases"][0]["repeats"] = 0; mutations.append(invalid)
        invalid = plan(); invalid["transient_window_s"] = [0.0, 2.5]; mutations.append(invalid)
        invalid = plan(); invalid["research"]["target_heading"] = 0.0; mutations.append(invalid)
        invalid = plan(); invalid["unknown"] = 1; mutations.append(invalid)
        for item in mutations:
            with self.subTest(item=item), self.assertRaises(ValueError):
                calibration.validate_plan(item)


class MotorCalibrationMathTests(unittest.TestCase):
    def test_yaw_unwrap_crosses_pi_continuously(self):
        previous = math.pi - 0.1
        current = -math.pi + 0.1
        result = calibration.unwrap_yaw(previous, current, previous)
        self.assertAlmostEqual(result, math.pi + 0.1, places=12)

    def test_summary_uses_physical_time_windows_and_world_yaw_sign(self):
        samples = []
        for index in range(13):
            time_s = index * 0.25
            samples.append(
                {
                    "sim_time_s": time_s,
                    "yaw_rad_unwrapped": 0.4 * time_s,
                    "yaw_rad_wrapped": 0.4 * time_s,
                    "tilt_deg": 2.0 + time_s,
                    "position_mm": [2.0 * time_s, -time_s, 1.0],
                }
            )
        summary = calibration.summarize_trial(samples, [0.0, 0.75], [2.0, 3.0], 0.02)
        self.assertAlmostEqual(summary["transient_yaw_rate_rad_s"], 0.4, places=12)
        self.assertAlmostEqual(summary["settled_yaw_rate_rad_s"], 0.4, places=12)
        self.assertEqual(summary["effective_settled_direction"], "positive_yaw_toward_world_positive_y")
        self.assertEqual(summary["displacement_mm"], [6.0, -3.0, 0.0])

    def test_direction_threshold_is_explicit(self):
        self.assertEqual(calibration.direction_label(0.02, 0.02), "below_predeclared_direction_threshold")
        self.assertEqual(calibration.direction_label(-0.021, 0.02), "negative_yaw_toward_world_negative_y")


if __name__ == "__main__":
    unittest.main()
