from __future__ import annotations

import math
import unittest

from flybrain.bench.experiments import controller_interventions as experiment


class ControllerInterventionParameterTests(unittest.TestCase):
    def test_defaults_and_plan_are_explicit(self):
        resolved = experiment.validate_parameters({})
        self.assertEqual(resolved, experiment.DEFAULT_PARAMETERS)
        self.assertIsNot(resolved["seeds"], experiment.DEFAULT_PARAMETERS["seeds"])
        planned = experiment.plan({})
        self.assertEqual(planned["factorial_trial_count"], 12)
        self.assertEqual(planned["repeat_trial_count"], 1)
        self.assertEqual(planned["estimated_trial_count"], 13)
        self.assertEqual(planned["estimated_physics_steps"], 195_000)

    def test_direction_is_normalized_and_trial_count_uses_seed_config(self):
        resolved = experiment.validate_parameters(
            {
                "seeds": [7, 11],
                "repeat_seed": 11,
                "pulse_direction": [0, 3, 4],
            }
        )
        self.assertEqual(resolved["pulse_direction"], [0.0, 0.6, 0.8])
        self.assertTrue(
            math.isclose(
                sum(value * value for value in resolved["pulse_direction"]),
                1.0,
                rel_tol=0.0,
                abs_tol=1e-15,
            )
        )
        self.assertEqual(experiment.plan(resolved)["estimated_trial_count"], 9)

    def test_rejects_unknown_and_non_json_shapes(self):
        invalid = (
            {"extra": 1},
            {1: "not-a-parameter-name"},
            {"seeds": (0, 1)},
            {"pulse_direction": (0, 1, 0)},
            {"descending_signal": [1, 1, 1]},
        )
        for parameters in invalid:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                experiment.validate_parameters(parameters)

    def test_rejects_invalid_seed_configurations(self):
        invalid = (
            {"seeds": []},
            {"seeds": [0, 0]},
            {"seeds": [True]},
            {"seeds": [-1]},
            {"seeds": [2**32]},
            {"repeat_seed": True},
            {"repeat_seed": 9},
        )
        for parameters in invalid:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                experiment.validate_parameters(parameters)

    def test_rejects_invalid_timing_and_sampling(self):
        invalid = (
            {"duration_s": True},
            {"duration_s": 0},
            {"duration_s": 30.0001},
            {"duration_s": 1.50005},
            {"pulse_start_s": 0},
            {"pulse_duration_s": 0},
            {"pulse_start_s": 1.49, "pulse_duration_s": 0.01},
            {"pulse_duration_s": 0.02005},
            {"sample_every_steps": True},
            {"sample_every_steps": 0},
        )
        for parameters in invalid:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                experiment.validate_parameters(parameters)

    def test_rejects_invalid_force_and_signal_configurations(self):
        invalid = (
            {"pulse_weight_multiple": True},
            {"pulse_weight_multiple": -0.01},
            {"pulse_weight_multiple": 10.01},
            {"pulse_weight_multiple": 10**1000},
            {"pulse_direction": [0, 0, 0]},
            {"pulse_direction": [1e308, 1e308, 0]},
            {"pulse_direction": [0, float("nan"), 1]},
            {"descending_signal": [1, True]},
            {"descending_signal": [-2.01, 1]},
            {"descending_signal": [1, float("inf")]},
        )
        for parameters in invalid:
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                experiment.validate_parameters(parameters)


if __name__ == "__main__":
    unittest.main()
