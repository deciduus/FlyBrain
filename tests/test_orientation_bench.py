from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from scripts.run_orientation_bench import (
    _input_hashes,
    calculate_metrics,
    extract_feedback_heading,
    run_bench,
    run_condition,
    validate_plan,
    wrap_angle,
)


ROOT = Path(__file__).resolve().parents[1]


class FakeOrientationApi:
    def __init__(self) -> None:
        self.actions: list[dict] = []
        self.sim_time = 0.0
        self.heading = 0.0
        self.target = 0.0
        self.experiment_id = "exp-test"
        self.input_hash = "same-input"

    def post_action(self, payload: dict) -> dict:
        self.actions.append(payload)
        action = payload["action"]
        if action == "reset":
            self.sim_time = 0.0
            self.heading = 0.0
            return {"paused": True, "sim_time_s": 0.0, "experiment": None}
        if action == "pause":
            return {"paused": True, "sim_time_s": self.sim_time}
        if action == "body_connect":
            return {"paused": True, "sim_time_s": self.sim_time}
        if action == "experiment_config":
            return {"paused": True, "sim_time_s": 0.0, "experiment": {"enabled": True, "id": self.experiment_id}}
        if action == "stimulus":
            self.target = float(payload["stimulus"]["parameters"]["beacon_angle_rad"])
            return {"paused": True, "sim_time_s": self.sim_time}
        if action == "step":
            samples = []
            for _ in range(payload["observations"]):
                self.sim_time += 0.02
                self.heading = self.target
                samples.append({
                    "sim_time_s": self.sim_time,
                    "feedback": {"heading_rad": self.heading, "observation_index": len(samples)},
                    "body": {"heading_rad": self.heading},
                    "stimulus": {"parameters": {"beacon_angle_rad": self.target}},
                    "body_tilt_deg": 1.0,
                    "input_hash": self.input_hash,
                })
            return {"paused": True, "sim_time_s": self.sim_time, "step_samples": samples}
        raise AssertionError(action)

    def get_state(self) -> dict:
        return {"status": "ready", "paused": True, "sim_time_s": self.sim_time}

    def get_history(self, limit: int) -> dict:
        raise AssertionError("run_condition must use step_samples, not a race-prone history poll")


def smoke_plan() -> dict:
    return json.loads((ROOT / "benchmarks/orientation-smoke.json").read_text(encoding="utf-8"))


class OrientationBenchTests(unittest.TestCase):
    def test_replay_hash_comparison_includes_every_sensory_substep(self):
        records = [{"applied_input_steps": [
            {"retina_luminance_sha256": letter * 64} for letter in "abcd"
        ]}]
        hashes = _input_hashes(records)
        self.assertEqual(hashes, [letter * 64 for letter in "abcd"])
        records[0]["applied_input_steps"][1]["retina_luminance_sha256"] = "e" * 64
        self.assertNotEqual(_input_hashes(records), hashes)
        records[0]["applied_input_steps"].pop()
        with self.assertRaises(ValueError):
            _input_hashes(records)

    def test_fixture_grid_and_declared_conditions(self):
        smoke = validate_plan(smoke_plan())
        self.assertEqual(smoke["total_observations"], 50)
        self.assertEqual(smoke["conditions"], ["live", "fixed", "replay", "replay_zero"])
        reference = json.loads((ROOT / "benchmarks/orientation-reference.json").read_text(encoding="utf-8"))
        self.assertEqual(validate_plan(reference)["total_observations"], 900)

    def test_wrap_angle_uses_shortest_signed_distance(self):
        self.assertAlmostEqual(wrap_angle(3.5), -2.7831853071795862)
        self.assertAlmostEqual(wrap_angle(-3.5), 2.7831853071795862)

    def test_replay_pairing_uses_feedback_heading_not_post_step_body_heading(self):
        sample = {"feedback": {"heading_rad": 0.25}, "body": {"heading_rad": 0.9}}
        self.assertEqual(extract_feedback_heading(sample), 0.25)

    def test_metrics_report_wrap_safe_error_and_sustained_acquisition(self):
        parameters = validate_plan(smoke_plan())
        history = []
        for index in range(50):
            sim_time = (index + 1) * 0.02
            target = 1.5707963267948966 if sim_time < 0.5 else -1.5707963267948966
            heading = target if sim_time >= 0.7 else 0.0
            history.append({"sim_time_s": sim_time, "feedback": {"heading_rad": heading}, "body": {"heading_rad": heading}, "stimulus": {"parameters": {"beacon_angle_rad": target}}, "body_tilt_deg": 2.0})
        metrics = calculate_metrics(history, parameters)
        self.assertEqual(metrics["missing_heading_samples"], 0)
        self.assertTrue(metrics["acquisition_reached"][0])
        self.assertAlmostEqual(metrics["first_sustained_acquisition_s"][0], 0.2)
        self.assertEqual(metrics["max_body_tilt_deg"], 2.0)

    def test_acquisition_does_not_cross_cue_or_schedule_boundaries(self):
        reference = json.loads((ROOT / "benchmarks/orientation-reference.json").read_text(encoding="utf-8"))
        parameters = validate_plan(reference)
        history = []
        segments = []
        elapsed = 0.0
        for schedule in parameters["cue_schedules"]:
            for cue in schedule["segments"]:
                end = elapsed + cue["duration_s"]
                segments.append((elapsed, end, cue["target_angle_rad"]))
                elapsed = end
        for start, end, target in segments:
            t = start + 0.02
            while t <= end + 1e-9:
                # The first changed interval never acquires; the second does.
                heading = target if start >= 9.0 else 0.0
                history.append({
                    "sim_time_s": t,
                    "body": {"heading_rad": heading},
                    "stimulus": {"parameters": {"beacon_angle_rad": target}},
                })
                t += 0.02
        metrics = calculate_metrics(history, parameters)
        self.assertIsNone(metrics["first_sustained_acquisition_s"][0])
        self.assertIsNotNone(metrics["first_sustained_acquisition_s"][1])

    def test_metrics_uses_interval_stimulus_at_exact_cue_boundary(self):
        parameters = validate_plan(smoke_plan())
        history = [
            {"sim_time_s": 0.50, "body": {"heading_rad": 1.5707963267948966}, "stimulus": {"parameters": {"beacon_angle_rad": 1.5707963267948966}}},
            {"sim_time_s": 0.52, "body": {"heading_rad": -1.5707963267948966}, "stimulus": {"parameters": {"beacon_angle_rad": -1.5707963267948966}}},
        ]
        metrics = calculate_metrics(history, parameters)
        self.assertEqual(metrics["angular_mae_rad"], 0.0)

    def test_condition_uses_nested_config_experiment_id_and_step_samples(self):
        api = FakeOrientationApi()
        parameters = validate_plan(smoke_plan())
        result = run_condition(api, "live", parameters)
        self.assertEqual(result["observations_acked"], 50)
        self.assertEqual(len(result["step_samples"]), 50)
        config = next(item for item in api.actions if item["action"] == "experiment_config")
        self.assertEqual(config["config"]["feedback_mode"], "live")
        self.assertEqual(config["config"]["motor_mode"], "normal")
        step_payloads = [item for item in api.actions if item["action"] == "step"]
        self.assertTrue(step_payloads)
        self.assertTrue(all(item["experiment_id"] == "exp-test" for item in step_payloads))
        self.assertEqual(api.actions[-1]["action"], "pause")

    def test_replay_requires_paired_live_headings(self):
        api = FakeOrientationApi()
        parameters = validate_plan(smoke_plan())
        with self.assertRaisesRegex(ValueError, "paired live"):
            run_condition(api, "replay", parameters)

    def test_bench_persists_all_four_attempts_without_history_poll(self):
        api = FakeOrientationApi()
        with tempfile.TemporaryDirectory() as temporary:
            run_dir = run_bench(api, smoke_plan(), Path(temporary))
            attempts = sorted(run_dir.glob("attempt-*.json"))
            self.assertEqual(len(attempts), 4)
            results = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(results["status"], "completed")
            self.assertEqual([item["condition"] for item in results["conditions"]], ["live", "fixed", "replay", "replay_zero"])
            for attempt in attempts:
                payload = json.loads(attempt.read_text(encoding="utf-8"))
                self.assertEqual(len(payload["step_samples"]), 50)


if __name__ == "__main__":
    unittest.main()
