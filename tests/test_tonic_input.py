from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("probe_tonic_input", ROOT / "scripts" / "probe_tonic_input.py")
probe = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(probe)


def plan() -> dict:
    return json.loads((ROOT / "benchmarks" / "tonic-input.json").read_text(encoding="utf-8"))


class TonicInputPlanTests(unittest.TestCase):
    def test_plan_resolves_fixed_24_condition_matrix(self) -> None:
        resolved = probe.load_plan(ROOT / "benchmarks" / "tonic-input.json")
        specs = probe.condition_specs(resolved)
        self.assertEqual(len(specs), 24)
        base = [item for item in specs if item["repeat_of"] is None]
        repeats = [item for item in specs if item["repeat_of"] is not None]
        self.assertEqual(len(base), 18)
        self.assertEqual(len(repeats), 6)
        self.assertEqual({item["lamina_bias"] for item in base}, {0.0, 6.0, 12.0})
        self.assertEqual(
            {item["stimulus"]["id"] for item in base},
            {"dark", "annotation_left", "annotation_right", "bilateral",
             "world_beacon_neg90", "world_beacon_pos90"},
        )

    def test_plan_rejects_bias_or_stimulus_search_space_changes(self) -> None:
        for mutate in (
            lambda value: value["parameters"].__setitem__("lamina_biases", [0, 3, 6, 9, 12]),
            lambda value: value["parameters"]["base_stimuli"][4].__setitem__("bearing_deg", -45),
            lambda value: value["parameters"].__setitem__("beacon_width", 0.2),
            lambda value: value["parameters"].__setitem__("repeat_stimulus_ids", ["dark"]),
        ):
            changed = plan()
            mutate(changed)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "plan.json"
                path.write_text(json.dumps(changed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    probe.load_plan(path)

    def test_drive_groups_account_for_retina_overwriting_lamina_overlap(self) -> None:
        drive = np.asarray([1.0, 7.0, 6.0, 0.0], dtype=np.float32)
        retina = np.asarray([0, 1], dtype=np.int32)
        lamina = np.asarray([1, 2], dtype=np.int32)
        overlap = np.asarray([1], dtype=np.int32)
        summary = probe.drive_group_summary(drive, retina, lamina, overlap)
        self.assertEqual(summary["retina_only"]["sum"], 1.0)
        self.assertEqual(summary["lamina_only"]["sum"], 6.0)
        self.assertEqual(summary["retina_lamina_overlap"]["sum"], 7.0)
        self.assertIn("overwrites", summary["assignment_order"])

    def test_repeat_gate_ignores_only_timing_and_catches_neural_change(self) -> None:
        observation = {
            "kernel_wall_seconds": 0.1,
            "spikes_interval": 2,
            "applied_input_steps": [{"kernel_wall_seconds": 0.02, "retina_luminance_sha256": "a" * 64}],
        }
        base = {
            "initial_state_selected_hashes": {"v": "x"},
            "input_luminance_sha256": "a" * 64,
            "per_cell_counts": {"total_counts_sha256": "b", "late_counts_sha256": "c"},
            "observations": [observation],
        }
        timing_changed = copy.deepcopy(base)
        timing_changed["observations"][0]["kernel_wall_seconds"] = 9.0
        timing_changed["observations"][0]["applied_input_steps"][0]["kernel_wall_seconds"] = 8.0
        self.assertTrue(probe.neural_repeat_equal(base, timing_changed))
        neural_changed = copy.deepcopy(timing_changed)
        neural_changed["observations"][0]["spikes_interval"] = 3
        self.assertFalse(probe.neural_repeat_equal(base, neural_changed))

    def test_cross_bias_gate_requires_all_three_identical_input_hashes(self) -> None:
        conditions = []
        for stimulus in probe.EXPECTED_STIMULI:
            for bias in probe.EXPECTED_BIASES:
                conditions.append({
                    "name": f"{stimulus['id']}-{bias}",
                    "stimulus_id": stimulus["id"],
                    "repeat_of": None,
                    "input_luminance_sha256": stimulus["id"],
                })
        self.assertTrue(all(item["same_input_hash_at_bias_0_6_12"] for item in probe.cross_bias_input_gates(conditions)))
        conditions[0]["input_luminance_sha256"] = "changed"
        self.assertFalse(probe.cross_bias_input_gates(conditions)[0]["same_input_hash_at_bias_0_6_12"])


if __name__ == "__main__":
    unittest.main()
