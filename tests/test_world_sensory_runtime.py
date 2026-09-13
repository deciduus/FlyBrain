import copy
import math
import unittest

import numpy as np

from flybrain.neural_runtime import NeuralRuntime, validate_stimulus
from tests.test_neural_experiment import make_runtime, configure
from tests.test_landmark_vision import environment
from scripts.run_orientation_bench import validate_plan, stimulus_for_target
from tests.test_orientation_bench import smoke_plan


class WorldSensoryRuntimeTests(unittest.TestCase):
    def test_positive_world_left_cue_moves_to_lower_image_u(self):
        runtime, brain, _ = make_runtime()
        brain.uv = np.array([[.25,.5],[.5,.5],[.75,.5]], dtype=np.float32)
        brain.retina = np.arange(3)
        runtime._stimulus = validate_stimulus({"type":"world_beacon", "parameters":{"beacon_angle_rad":math.pi/2}})
        self.assertEqual(int(np.argmax(runtime._make_luminance(0))), 0)
        runtime._stimulus["parameters"]["beacon_angle_rad"] = -math.pi/2
        self.assertEqual(int(np.argmax(runtime._make_luminance(0))), 2)
        runtime._stimulus["type"] = "beacon"
        self.assertEqual(int(np.argmax(runtime._make_luminance(0))), 0)

    def test_landmark_input_comes_from_physical_pose_not_beacon_parameter(self):
        runtime, brain, _ = make_runtime()
        brain.uv = np.array([[.5,.5],[.75,.5],[.25,.5],[.5,0]], dtype=np.float32)
        runtime._body_state = {"environment":environment()}
        runtime._stimulus = validate_stimulus({"type":"landmark"})
        before = runtime._make_luminance(0)
        runtime._stimulus["parameters"]["beacon_angle_rad"] = math.pi
        np.testing.assert_array_equal(runtime._make_luminance(0), before)
        runtime._body_state["environment"]["sensor_pose"]["rotation_world_from_sensor"] = [[0,-1,0],[1,0,0],[0,0,1]]
        after = runtime._make_luminance(0)
        self.assertFalse(np.array_equal(before, after))
        self.assertEqual(runtime._sensory_geometry["rays"]["hit_receptors"], 1)

    def test_pose_sensory_record_is_copied_before_physics_advance(self):
        runtime, brain, _ = make_runtime()
        brain.uv = np.array([[.5,.5],[.75,.5],[.25,.5],[.5,0]], dtype=np.float32)
        runtime._body_state = {"environment":environment()}
        runtime._stimulus = validate_stimulus({"type":"landmark"})
        configure(runtime)
        runtime._advance_observation()
        sample = runtime.get_history(1)["samples"][0]
        self.assertEqual(len(sample["applied_input_steps"]), 4)
        for item in sample["applied_input_steps"]:
            self.assertEqual(item["sensory_geometry"]["environment"]["sensor_pose"]["origin_xyz_mm"], [0,0,1])
        self.assertEqual(sample["decoder"]["body_drive"], [.7,.3])

    def test_missing_pose_and_heading_only_replay_are_rejected(self):
        runtime, _, _ = make_runtime()
        runtime._stimulus = validate_stimulus({"type":"landmark"})
        with self.assertRaises(ValueError):
            runtime._make_luminance(0)
        runtime._body_state = {"environment":environment()}
        with self.assertRaisesRegex(ValueError, "full-pose"):
            configure(runtime, mode="fixed")
        runtime._state["body"]["requested"] = False
        with self.assertRaisesRegex(ValueError, "Connect"):
            runtime._make_luminance(0)

    def test_heldout_plan_keeps_stimulus_type_explicit(self):
        plan = smoke_plan()
        plan["parameters"]["stimulus_type"] = "world_beacon"
        self.assertEqual(validate_plan(plan)["stimulus_type"], "world_beacon")
        self.assertEqual(stimulus_for_target(.25, "world_beacon")["type"], "world_beacon")
        plan["parameters"]["stimulus_type"] = "landmark"
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_disconnect_payload_hides_environment_but_pause_can_hold_it(self):
        runtime, _, _ = make_runtime()
        runtime._body_state = {"environment":environment()}
        held = runtime._body_payload(requested=True, status="waiting")
        self.assertEqual(held["environment"]["name"], "landmark_arena")
        self.assertEqual(held["arena_frame_url"], "/api/body-arena-frame.jpg")
        disconnected = runtime._body_payload(requested=False, status="off")
        self.assertIsNone(disconnected["environment"])
        self.assertIsNone(disconnected["arena_frame_url"])


if __name__ == "__main__":
    unittest.main()
