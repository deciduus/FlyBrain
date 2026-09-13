"""Focused contract checks for the external neural-to-body bridge.

These tests do not instantiate the 166k-cell graph.  They exercise the
boundary that protects the body simulator from malformed, stale, or detached
neural commands; the end-to-end service check remains a separate bounded
probe once the runtime patch is available.
"""

from __future__ import annotations

import math
import threading
import unittest

import numpy as np

from flybrain.runtime import FlyRuntime, _QueuedCommand, validate_neural_step


TIMESTEP_S = 0.0001


def payload(**overrides):
    value = {
        "bridge_id": "bridge-test",
        "sequence": 1,
        "drive": [0.25, 1.1],
        "duration_s": 0.02,
    }
    value.update(overrides)
    return value


class NeuralValidationTests(unittest.TestCase):
    def test_valid_neural_step_returns_bounded_drive_and_exact_physics_steps(self):
        drive, steps = validate_neural_step(payload(), TIMESTEP_S)
        self.assertEqual(drive, (0.25, 1.1))
        self.assertEqual(steps, 200)
        self.assertAlmostEqual(steps * TIMESTEP_S, 0.02)

    def test_neural_duration_maps_to_integer_physics_steps(self):
        for duration_s, expected_steps in [(0.0001, 1), (0.005, 50), (0.05, 500)]:
            with self.subTest(duration_s=duration_s):
                _, steps = validate_neural_step(payload(duration_s=duration_s), TIMESTEP_S)
                self.assertEqual(steps, expected_steps)

    def test_neural_step_rejects_malformed_or_unsafe_payloads(self):
        invalid = [
            {"bridge_id": ""}, {"bridge_id": "x" * 129}, {"bridge_id": 7},
            {"sequence": True}, {"sequence": 0}, {"drive": [0.1]},
            {"drive": [0.1, 1.5]}, {"drive": [-0.01, 0.1]},
            {"drive": [math.nan, 0.1]}, {"drive": [0.1, math.inf]},
            {"duration_s": 0.00009}, {"duration_s": 0.0501},
            {"duration_s": math.nan}, {"duration_s": math.inf},
        ]
        for bad in invalid:
            with self.subTest(bad=bad):
                with self.assertRaises((TypeError, ValueError)):
                    validate_neural_step(payload(**bad), TIMESTEP_S)

    def test_neural_step_rejects_invalid_timestep(self):
        with self.assertRaises((TypeError, ValueError)):
            validate_neural_step(payload(), 0.0)
        with self.assertRaises((TypeError, ValueError)):
            validate_neural_step(payload(), math.nan)


class _FakeData:
    time = 0.0


class _FakeSimulation:
    timestep = TIMESTEP_S

    def __init__(self):
        self.mj_data = _FakeData()
        self.steps = 0

    def step(self):
        self.steps += 1
        self.mj_data.time += self.timestep


class _FakeReader:
    def read(self):
        return (np.zeros(6), np.ones(6, dtype=bool))

    def apply(self, joint_angles, adhesion):
        assert len(joint_angles) == 2
        assert len(adhesion) == 2


class _FakeController:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def step(self, signal, *_observation):
        self.calls += 1
        if self.fail:
            raise RuntimeError("body command failed")
        return np.zeros(2), np.zeros(2)


def fake_runtime(*, fail=False):
    runtime = FlyRuntime.__new__(FlyRuntime)
    runtime._lock = threading.RLock()
    runtime._state = {
        "paused": True,
        "control": "idle",
        "control_source": "manual",
        "trial_complete": False,
        "bridge": {"connected": False, "id": None, "last_sequence": 0,
                    "drive": [0.0, 0.0], "last_step_duration_s": 0.0},
    }
    runtime._bridge_id = None
    runtime._bridge_sequence = 0
    runtime._sim = _FakeSimulation()
    runtime._reader = _FakeReader()
    runtime._controller = _FakeController(fail=fail)
    runtime._np = np
    runtime._active_segment_start = None
    runtime._active_wall_s = 0.0
    runtime._publish_frame = lambda **_kwargs: None

    def publish_state(**kwargs):
        for key in ("paused", "control", "trial_complete", "pause_reason"):
            if key in kwargs and kwargs[key] is not None:
                runtime._state[key] = kwargs[key]

    runtime._publish_state = publish_state
    return runtime


def command(runtime, action):
    queued = _QueuedCommand(payload=action, done=threading.Event())
    runtime._apply_command(queued)
    return queued


class NeuralBodyBridgeTests(unittest.TestCase):
  def test_neural_attach_and_step_are_paused_exact_lockstep_with_no_autocontinuation(self):
    runtime = fake_runtime()
    runtime._attach_neural({"bridge_id": "bridge-test"})

    runtime._advance_neural(payload())
    self.assertEqual(runtime._sim.steps, 200)
    self.assertAlmostEqual(runtime._sim.mj_data.time, 0.02)
    self.assertTrue(runtime._state["paused"])
    self.assertEqual(runtime._state["control"], "neural")
    self.assertEqual(runtime._state["control_source"], "neural")
    self.assertEqual(runtime._state["bridge"]["last_sequence"], 1)
    self.assertEqual(runtime._state["bridge"]["drive"], [0.25, 1.1])
    self.assertAlmostEqual(runtime._state["bridge"]["last_step_duration_s"], 0.02)

    with self.assertRaisesRegex(ValueError, "repeated or out of order"):
        runtime._advance_neural(payload())
    self.assertEqual(runtime._sim.steps, 200)


  def test_neural_invalid_drive_or_duration_cannot_advance_body(self):
    runtime = fake_runtime()
    runtime._attach_neural({"bridge_id": "bridge-test"})
    for bad in (payload(drive=[1.41, 0.0]), payload(drive=[math.nan, 0.0]), payload(duration_s=0.0501)):
        with self.assertRaises((TypeError, ValueError)):
            runtime._advance_neural(bad)
    self.assertEqual(runtime._sim.steps, 0)


  def test_manual_control_revokes_neural_lease_and_old_steps_fail(self):
    runtime = fake_runtime()
    runtime._attach_neural({"bridge_id": "bridge-test"})
    result = command(runtime, {"action": "control", "control": "forward"})

    self.assertIsNone(result.error)
    self.assertEqual(runtime._state["control_source"], "manual")
    self.assertFalse(runtime._state["bridge"]["connected"])
    with self.assertRaisesRegex(ValueError, "stale or detached"):
        runtime._advance_neural(payload())
    self.assertEqual(runtime._sim.steps, 0)


  def test_detach_revokes_only_matching_lease_and_body_failure_is_safe(self):
    runtime = fake_runtime()
    runtime._attach_neural({"bridge_id": "bridge-test"})
    stale_detach = command(runtime, {"action": "neural_detach", "bridge_id": "other"})
    self.assertIsNotNone(stale_detach.error)
    self.assertIn("stale or already detached", str(stale_detach.error))
    self.assertEqual(runtime._bridge_id, "bridge-test")

    detached = command(runtime, {"action": "neural_detach", "bridge_id": "bridge-test"})
    self.assertIsNone(detached.error)
    self.assertIsNone(runtime._bridge_id)
    self.assertFalse(runtime._state["bridge"]["connected"])

    runtime._attach_neural({"bridge_id": "bridge-test"})

    runtime._controller.fail = True
    with self.assertRaisesRegex(RuntimeError, "body command failed"):
        runtime._advance_neural(payload())
    self.assertIsNone(runtime._bridge_id)
    self.assertEqual(runtime._state["control_source"], "manual")
    self.assertFalse(runtime._state["bridge"]["connected"])
