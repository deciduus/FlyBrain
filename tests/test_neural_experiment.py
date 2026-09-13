from __future__ import annotations

import copy
import math
import threading
import unittest

import numpy as np

from flybrain.neural_runtime import NeuralRuntime, validate_action


class FakeBrain:
    def __init__(self) -> None:
        self.n = 4
        self.sim_ms = 0.0
        self.retina = np.arange(4, dtype=np.int32)
        self.uv = np.asarray([[0.10, 0.5], [0.25, 0.5], [0.55, 0.5], [0.80, 0.5]], dtype=float)
        self.luminances: list[np.ndarray] = []

    def step(self, luminance, _duration_ms, **_kwargs):
        self.luminances.append(np.asarray(luminance).copy())
        self.sim_ms += 5.0
        return np.zeros(self.n, dtype=np.int32), 0.0


class FakeDecoder:
    def decode(self, _counts, _seconds):
        return {
            "forward": 0.7,
            "turn": 0.2,
            "body_drive": [0.7, 0.3],
            "readouts": [],
        }

    def reset(self):
        pass


class FakeBodyBridge:
    def __init__(self, fail_on_step: int | None = None):
        self.bridge_id = None
        self.sequence = 0
        self.steps = 0
        self.drives: list[list[float]] = []
        self.fail_on_step = fail_on_step

    def attach(self):
        self.bridge_id = "fake-bridge"
        self.sequence = 0
        return self._state()

    def step(self, drive):
        self.steps += 1
        if self.fail_on_step is not None and self.steps >= self.fail_on_step:
            self.bridge_id = None
            raise RuntimeError("fake body step failed")
        self.sequence += 1
        self.drives.append(list(drive))
        return self._state()

    def detach(self):
        self.bridge_id = None
        return True

    def reset_body(self):
        return self._state()

    def _state(self):
        return {
            "bridge": {"connected": self.bridge_id is not None, "id": self.bridge_id,
                        "last_sequence": self.sequence, "drive": [0.0, 0.0],
                        "last_step_duration_s": 0.02},
            "heading_rad": 0.0,
            "position_mm": [0.0, 0.0, 1.0],
            "sim_time_s": self.steps * 0.02,
            "observability": {"body_tilt_deg": 1.0, "body_height_mm": 1.0},
        }


def make_runtime(*, fail_on_step: int | None = None) -> tuple[NeuralRuntime, FakeBrain, FakeBodyBridge]:
    brain = FakeBrain()
    bridge = FakeBodyBridge(fail_on_step=fail_on_step)
    runtime = NeuralRuntime(brain_factory=lambda: brain, body_bridge=bridge)
    runtime._brain = brain
    runtime._decoder = FakeDecoder()
    runtime._process = None
    runtime._state.update(status="ready", paused=True, sim_time_s=0.0)
    runtime._state["body"] = runtime._body_payload(requested=True, status="waiting")
    runtime._retina_sides = np.asarray(["L", "L", "R", "R"])
    runtime._left_positions = np.asarray([0, 1], dtype=np.int32)
    runtime._right_positions = np.asarray([2, 3], dtype=np.int32)
    runtime._preview_bins = np.asarray([0, 1, 2, 3], dtype=np.int32)
    runtime._preview_counts = np.ones(4, dtype=np.int32)
    runtime._preview = lambda _luminance: {"values": []}
    runtime._publish_stimulus_preview = lambda: None
    runtime._anatomy = None
    runtime._source_hashes = {"graph_sha256": "graph"}
    runtime._stop = threading.Event()
    runtime._stimulus = {
        "type": "beacon",
        "parameters": {
            "background": 0.0, "intensity": 1.0, "contrast": 1.0,
            "spatial_cycles": 2.0, "temporal_hz": 1.0,
            "beacon_angle_rad": 0.0, "beacon_width": 0.12,
        },
    }
    return runtime, brain, bridge


def configure(runtime: NeuralRuntime, *, mode="live", motor="normal", headings=None):
    config = {"feedback_mode": mode, "motor_mode": motor,
              "fixed_heading_rad": 1.1, "replay_headings": headings or []}
    runtime._configure_experiment(config)
    return runtime._experiment["id"]


class NeuralExperimentTests(unittest.TestCase):
    def test_fixed_and_live_feedback_change_beacon_encoder(self):
        runtime, brain, _ = make_runtime()
        runtime._stimulus["parameters"]["beacon_angle_rad"] = 0.8
        runtime._body_state = {"heading_rad": -0.7, "bridge": {"connected": True, "id": "fake-bridge"},
                               "position_mm": [0.0, 0.0, 1.0], "sim_time_s": 0.0,
                               "observability": {"body_tilt_deg": 1.0}}
        configure(runtime, mode="live")
        runtime._advance_observation()
        live = brain.luminances[0].copy()
        runtime._experiment = copy.deepcopy(runtime._experiment)
        runtime._experiment["enabled"] = False
        brain.luminances.clear()
        runtime._state["sim_time_s"] = 0.0
        runtime._brain.sim_ms = 0.0
        configure(runtime, mode="fixed")
        runtime._advance_observation()
        fixed = brain.luminances[0].copy()
        self.assertFalse(np.array_equal(live, fixed))

    def test_replay_selects_each_heading_and_exhaustion_prevents_advance(self):
        runtime, brain, _ = make_runtime()
        runtime._stimulus["parameters"]["beacon_angle_rad"] = 0.8
        experiment_id = configure(runtime, mode="replay", headings=[0.2])
        result = runtime._step_experiment({"experiment_id": experiment_id, "observations": 1}, None)
        self.assertEqual(result["step_samples"][0]["feedback"]["heading_rad"], 0.2)
        sim_before = brain.sim_ms
        with self.assertRaisesRegex(ValueError, "exceeds"):
            runtime._step_experiment({"experiment_id": experiment_id, "observations": 1}, None)
        self.assertEqual(brain.sim_ms, sim_before)

    def test_stale_id_and_pause_abort_experiment(self):
        runtime, brain, bridge = make_runtime()
        experiment_id = configure(runtime)
        with self.assertRaisesRegex(ValueError, "current paused experiment ID"):
            runtime._step_experiment({"experiment_id": "stale", "observations": 1}, None)
        self.assertEqual(brain.sim_ms, 0.0)
        command = type("Command", (), {"payload": {"action": "pause"}, "cancelled": None,
                                        "result": None, "error": None, "done": threading.Event(),
                                        "started": None})()
        runtime._apply_command(command)
        self.assertFalse(runtime._experiment["enabled"])
        self.assertIsNone(bridge.bridge_id)
        self.assertEqual(runtime._state["sim_time_s"], 0.0)

    def test_partial_step_leaves_failed_last_step_audit(self):
        runtime, brain, _ = make_runtime(fail_on_step=2)
        experiment_id = configure(runtime)
        with self.assertRaisesRegex(RuntimeError, "body connection failed"):
            runtime._step_experiment({"experiment_id": experiment_id, "observations": 3}, None)
        self.assertEqual(runtime._state["last_step"]["status"], "failed")
        self.assertEqual(runtime._state["last_step"]["completed"], 2)
        self.assertEqual(brain.sim_ms, 5.0 * 4 * 2)
        self.assertFalse(runtime._experiment["enabled"])

    def test_config_rejects_active_recording(self):
        runtime, _, _ = make_runtime()
        runtime._record_handle = object()
        with self.assertRaisesRegex(ValueError, "before starting its recording"):
            runtime._configure_experiment({"feedback_mode": "live", "motor_mode": "normal",
                                           "fixed_heading_rad": 0.0, "replay_headings": []})

    def test_zero_motor_preserves_decoder_and_applies_zero_drive(self):
        runtime, _, bridge = make_runtime()
        experiment_id = configure(runtime, motor="zero")
        result = runtime._step_experiment({"experiment_id": experiment_id, "observations": 1}, None)
        sample = result["step_samples"][0]
        self.assertEqual(sample["decoder"]["body_drive"], [0.7, 0.3])
        self.assertEqual(sample["motor_applied_drive"], [0.0, 0.0])
        self.assertEqual(bridge.drives[-1], [0.0, 0.0])

    def test_validator_rejects_replay_without_sequence_and_accepts_exact_step(self):
        with self.assertRaises(ValueError):
            validate_action({"action": "experiment_config", "config": {"feedback_mode": "replay", "motor_mode": "normal"}})
        parsed = validate_action({"action": "step", "observations": 10, "experiment_id": "x"})
        self.assertEqual(parsed["observations"], 10)


if __name__ == "__main__":
    unittest.main()
