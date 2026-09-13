from __future__ import annotations

import hashlib
import threading
import time
import unittest

import numpy as np

from flybrain.neural_runtime import BodyBridge, FixedReadoutDecoder, NeuralRuntime, validate_action, validate_stimulus


READOUTS = [
    {"index": 0, "id": "r", "type": "DNp20", "side": "R"},
    {"index": 1, "id": "l", "type": "DNp20", "side": "L"},
    {"index": 2, "id": "f1", "type": "DNpe017", "side": "L"},
    {"index": 3, "id": "f2", "type": "DNpe017", "side": "R"},
    {"index": 4, "id": "natural", "type": "DNa02", "side": "R"},
]


class _StimulusBrain:
    def __init__(self) -> None:
        self.retina = np.arange(4, dtype=np.int32)
        self.uv = np.array([[0.1, 0.2], [0.3, 0.8], [0.7, 0.2], [0.9, 0.8]], dtype=np.float32)


class _RecordedBodyBridge(BodyBridge):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[dict] = []

    def _post(self, payload: dict) -> dict:
        self.requests.append(payload)
        if payload["action"] == "neural_detach":
            return {"bridge": {"id": None, "connected": False, "last_sequence": 0}}
        return {
            "bridge": {"id": payload.get("bridge_id"), "connected": True,
                       "last_sequence": payload.get("sequence", 0)},
            "heading_rad": 0.0,
            "fly_position_mm": [0.0, 0.0, 0.8],
        }


class _FailedStepBridge(_RecordedBodyBridge):
    def _post(self, payload: dict) -> dict:
        self.requests.append(payload)
        if payload["action"] == "neural_step":
            return {"bridge": {"id": "wrong-lease", "connected": True,
                               "last_sequence": payload["sequence"]}}
        if payload["action"] == "neural_detach":
            return {"bridge": {"id": None, "connected": False, "last_sequence": 0}}
        return {"bridge": {"id": payload.get("bridge_id"), "connected": True,
                           "last_sequence": payload.get("sequence", 0)}}


class NeuralRuntimeTests(unittest.TestCase):
    def test_fixed_decoder_is_quiet_without_spikes_and_direction_is_crossed_to_cpg(self) -> None:
        quiet = FixedReadoutDecoder(READOUTS).decode(np.zeros(5, dtype=np.int32), 0.02)
        self.assertEqual(quiet["forward"], 0)
        self.assertEqual(quiet["turn"], 0)
        self.assertEqual(quiet["body_drive"], [0, 0])

        right = FixedReadoutDecoder(READOUTS).decode(np.array([1, 0, 2, 2, 0]), 0.02)
        self.assertGreater(right["turn"], 0)
        self.assertGreater(right["body_drive"][0], right["body_drive"][1])
        self.assertGreater(right["body_drive"][1], 0)

        left = FixedReadoutDecoder(READOUTS).decode(np.array([0, 1, 2, 2, 0]), 0.02)
        self.assertLess(left["turn"], 0)
        self.assertGreater(left["body_drive"][1], left["body_drive"][0])
        self.assertGreater(left["body_drive"][0], 0)
        self.assertTrue(all(0 <= value <= 1.4 for value in left["body_drive"] + right["body_drive"]))

    def test_stimulus_validation_is_strict_and_pulse_stays_on_five_ms_grid(self) -> None:
        resolved = validate_stimulus({"type": "beacon", "parameters": {"intensity": 0.7}})
        self.assertEqual(resolved["parameters"]["intensity"], 0.7)
        self.assertEqual(set(resolved["parameters"]), {
            "background", "intensity", "contrast", "spatial_cycles", "temporal_hz",
            "beacon_angle_rad", "beacon_width",
        })
        with self.assertRaisesRegex(ValueError, "unknown stimulus fields"):
            validate_stimulus({"type": "left", "policy": "hidden"})
        with self.assertRaisesRegex(ValueError, "must be a number"):
            validate_stimulus({"type": "left", "parameters": {"intensity": True}})
        with self.assertRaisesRegex(ValueError, "multiple of 5 ms"):
            validate_action({"action": "pulse", "stimulus": {"type": "left"}, "duration_ms": 7})

    def test_side_and_moving_inputs_use_cached_mapping_without_mutating_model(self) -> None:
        runtime = NeuralRuntime()
        runtime._brain = _StimulusBrain()
        runtime._left_positions = np.array([0, 1], dtype=np.int32)
        runtime._right_positions = np.array([2, 3], dtype=np.int32)
        before_uv = runtime._brain.uv.copy()
        runtime._stimulus = validate_stimulus(
            {"type": "left", "parameters": {"background": 0.1, "intensity": 0.8}}
        )
        np.testing.assert_array_equal(runtime._make_luminance(0),
                                      np.array([0.8, 0.8, 0.1, 0.1], dtype=np.float32))
        runtime._stimulus = validate_stimulus(
            {"type": "right", "parameters": {"background": 0.1, "intensity": 0.8}}
        )
        np.testing.assert_array_equal(runtime._make_luminance(0),
                                      np.array([0.1, 0.1, 0.8, 0.8], dtype=np.float32))
        runtime._stimulus = validate_stimulus({"type": "moving_pattern"})
        moving = runtime._make_luminance(0.125)
        self.assertEqual(moving.shape, (4,))
        self.assertTrue(np.isfinite(moving).all() and np.all((moving >= 0) & (moving <= 1)))
        np.testing.assert_array_equal(runtime._brain.uv, before_uv)

    def test_body_bridge_uses_new_lease_and_strict_monotonic_sequence(self) -> None:
        bridge = _RecordedBodyBridge()
        bridge.attach()
        bridge.step([0.2, 0.3])
        bridge.step([0.4, 0.5])
        self.assertTrue(bridge.detach())
        self.assertEqual([request["action"] for request in bridge.requests],
                         ["neural_attach", "neural_step", "neural_step", "neural_detach"])
        self.assertEqual([bridge.requests[1]["sequence"], bridge.requests[2]["sequence"]], [1, 2])
        self.assertEqual(bridge.requests[1]["duration_s"], 0.02)
        self.assertEqual(bridge.requests[-1]["bridge_id"], bridge.requests[0]["bridge_id"])

    def test_bad_step_ack_preserves_matching_lease_for_cleanup(self) -> None:
        bridge = _FailedStepBridge()
        bridge.attach()
        lease = bridge.bridge_id
        with self.assertRaisesRegex(RuntimeError, "ID acknowledgement mismatch"):
            bridge.step([0.2, 0.3])
        self.assertEqual(bridge.bridge_id, lease)
        self.assertTrue(bridge.detach())
        self.assertEqual(bridge.requests[-1], {"action": "neural_detach", "bridge_id": lease})
        self.assertIsNone(bridge.bridge_id)

    def test_state_returns_nested_copy(self) -> None:
        runtime = NeuralRuntime()
        state = runtime.get_state()
        state["stimulus"]["parameters"]["intensity"] = 0.25
        self.assertEqual(runtime.get_state()["stimulus"]["parameters"]["intensity"], 1.0)

    def test_body_failure_stays_visible_until_an_explicit_action(self) -> None:
        runtime = NeuralRuntime()
        failed = runtime._body_payload(
            requested=False,
            status="lease_cleanup_uncertain",
            error="matching detach was not acknowledged",
        )
        with runtime._lock:
            runtime._state["body"] = failed
        self.assertEqual(runtime._advance_body([0.0, 0.0]), failed)
        self.assertEqual(runtime.get_state()["body"]["status"], "lease_cleanup_uncertain")

    def test_started_command_finishes_within_cleanup_grace(self) -> None:
        runtime = NeuralRuntime()
        with runtime._lock:
            runtime._state["status"] = "ready"

        def worker() -> None:
            command = runtime._commands.get(timeout=0.2)
            command.started.set()
            time.sleep(0.03)
            command.result = {"completed": True}
            command.done.set()

        thread = threading.Thread(target=worker)
        thread.start()
        result = runtime.command({"action": "pause"}, timeout=0.005)
        thread.join(timeout=0.2)
        self.assertEqual(result, {"completed": True})

    def test_queued_command_is_cancelled_before_start(self) -> None:
        runtime = NeuralRuntime()
        with runtime._lock:
            runtime._state["status"] = "ready"
        with self.assertRaisesRegex(TimeoutError, "cancelled before it started"):
            runtime.command({"action": "pause"}, timeout=0.001)
        queued = runtime._commands.get_nowait()
        self.assertTrue(queued.cancelled.is_set())
        self.assertFalse(queued.started.is_set())

    def test_input_record_hashes_exact_float32_layout_and_applied_stimulus(self) -> None:
        luminance = np.array([0.0, 0.5, 1.0], dtype=np.float32)
        stimulus = validate_stimulus({"type": "left"})
        record = NeuralRuntime._input_step_record(luminance, stimulus, 0.0, 0.005)
        digest = hashlib.sha256()
        digest.update(b"float32")
        digest.update(b"(3,)")
        digest.update(luminance.tobytes())
        self.assertEqual(record["retina_luminance_sha256"], digest.hexdigest())
        self.assertEqual(record["stimulus"], stimulus)
        self.assertEqual(record["end_sim_time_s"] - record["start_sim_time_s"], 0.005)
        changed = NeuralRuntime._input_step_record(luminance + 0.01, stimulus, 0.0, 0.005)
        self.assertNotEqual(record["retina_luminance_sha256"], changed["retina_luminance_sha256"])


if __name__ == "__main__":
    unittest.main()
