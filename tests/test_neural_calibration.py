from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("calibrate_neural_direction", PROJECT_ROOT / "scripts" / "calibrate_neural_direction.py")
assert SPEC and SPEC.loader
calibration = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calibration)


class NeuralCalibrationTests(unittest.TestCase):
    def test_plan_keeps_held_out_bearings_out_of_calibration_conditions(self) -> None:
        plan = calibration.load_plan(PROJECT_ROOT / "benchmarks" / "neural-calibration.json")
        conditions = calibration.condition_specs(plan["parameters"])
        selected = {condition.get("bearing_deg") for condition in conditions if "bearing_deg" in condition}
        self.assertEqual(len(conditions), 15)
        self.assertTrue(selected.isdisjoint(plan["parameters"]["reserved_held_out_bearings_deg"]))

        invalid = copy.deepcopy(plan)
        invalid["parameters"]["bearings_deg"][0] = -157.5
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "invalid.json"
            path.write_text(json.dumps(invalid), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "canonical bearings"):
                calibration.load_plan(path)

    def test_production_encoder_respects_rotation_and_pi_seam(self) -> None:
        uv = np.array([[0.0, 0.5], [0.25, 0.25], [0.5, 0.5], [0.75, 0.75]], dtype=np.float64)
        encoder = calibration._encoder_for(uv, np.array([0, 1]), np.array([2, 3]))
        parameters = calibration.load_plan(PROJECT_ROOT / "benchmarks" / "neural-calibration.json")["parameters"]
        checks = calibration.encoder_invariants(encoder, parameters)
        self.assertTrue(checks["same_relative_cue_heading"]["vectors_exactly_equal"])
        self.assertTrue(checks["pi_seam"]["vectors_exactly_equal"])

    def test_calibration_vector_matches_actual_nativebrain_uv_production_encoder(self) -> None:
        source_root = PROJECT_ROOT / ".runtime" / "brain" / "source"
        graph_path = source_root / "outputs" / "doom" / "malecns_v1" / "graph.npz"
        kernel_path = source_root / "outputs" / "doom" / "libneural.dll"
        NativeBrain = calibration.import_native_brain(source_root, kernel_path)
        brain = NativeBrain(str(graph_path))
        retina = calibration._bounded_indexes(brain.retina, int(brain.n), "retina")
        uv = np.asarray(brain.uv)
        left = np.arange(0, len(retina) // 2, dtype=np.int32)
        right = np.arange(len(retina) // 2, len(retina), dtype=np.int32)
        encoder = calibration._encoder_for(uv, left, right)
        parameters = calibration.load_plan(PROJECT_ROOT / "benchmarks" / "neural-calibration.json")["parameters"]
        candidate, stimulus = calibration.build_luminance(
            encoder, kind="beacon", bearing_deg=45.0, parameters=parameters, heading_rad=0.0,
        )
        production = calibration.NeuralRuntime()
        production._brain = brain
        production._left_positions = left
        production._right_positions = right
        production._body_state = None
        production._stimulus = stimulus
        production._experiment = {
            "enabled": True, "feedback_mode": "fixed", "fixed_heading_rad": 0.0,
            "motor_mode": "zero", "id": None, "observation_index": 0, "replay_length": 0,
        }
        expected = np.ascontiguousarray(production._make_luminance(0.0), dtype=np.float32)
        np.testing.assert_array_equal(candidate, expected)
        self.assertEqual(calibration.input_hash(candidate), calibration.input_hash(expected))

    def test_duplicate_readout_cells_are_preserved_before_type_side_sum(self) -> None:
        cells = [
            {"id": "one", "index": 1, "type": "DNp20", "side": "R", "spikes_interval": 2, "rate_hz_ema": 3.5},
            {"id": "two", "index": 2, "type": "DNp20", "side": "R", "spikes_interval": 4, "rate_hz_ema": 7.5},
        ]
        summed = calibration.aggregate_readouts(cells)
        self.assertEqual(summed["DNp20:R"], {
            "type": "DNp20", "side": "R", "cells": 2,
            "spikes_interval_sum": 6, "rate_hz_ema_sum": 11.0,
        })

    def test_repeat_gate_excludes_wall_timing_but_not_neural_records(self) -> None:
        first = [{"spikes_interval": 7, "kernel_wall_seconds": 0.01,
                  "applied_input_steps": [{"retina_luminance_sha256": "x", "kernel_wall_seconds": 0.002}]}]
        timing_changed = [{"spikes_interval": 7, "kernel_wall_seconds": 0.03,
                           "applied_input_steps": [{"retina_luminance_sha256": "x", "kernel_wall_seconds": 0.004}]}]
        activity_changed = [{"spikes_interval": 8, "kernel_wall_seconds": 0.03,
                             "applied_input_steps": [{"retina_luminance_sha256": "x", "kernel_wall_seconds": 0.004}]}]
        self.assertTrue(calibration.neural_observations_equal(first, timing_changed))
        self.assertFalse(calibration.neural_observations_equal(first, activity_changed))


if __name__ == "__main__":
    unittest.main()
