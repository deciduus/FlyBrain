from __future__ import annotations

import unittest

import numpy as np

from app import landmark_from_environment
from flybrain.landmark import LandmarkConfig
from flybrain.runtime import FlyRuntime


class LandmarkBodyContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config = LandmarkConfig(id="beacon")
        cls.runtime = FlyRuntime(landmark=cls.config)
        # Private synchronous construction keeps this integration test isolated
        # from the live thread and services.
        cls.runtime._initialize()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.runtime._renderer.close()

    def test_compiled_cylinder_matches_sensor_config_and_has_explicit_contacts(self) -> None:
        state = self.runtime.get_state()
        environment = state["environment"]
        geometry = environment["geometry"]
        self.assertEqual(environment["name"], "landmark_arena")
        self.assertEqual(geometry["source"], "compiled_mujoco_model")
        self.assertEqual(geometry["geom_type"], "cylinder")
        self.assertEqual(geometry["center_xyz_mm"], list(self.config.center_xyz_mm))
        self.assertEqual(geometry["radius_mm"], self.config.radius_mm)
        self.assertEqual(geometry["half_height_mm"], self.config.height_mm / 2)
        self.assertEqual(geometry["height_mm"], self.config.height_mm)
        self.assertEqual(geometry["explicit_fly_contact_pair_count"], 36)
        self.assertTrue(geometry["native_contact_capable"])
        self.assertTrue(geometry["verified_matches_config"])
        self.assertEqual(geometry["material"]["name"], "flybrain_landmark_amber")
        self.assertGreater(geometry["material"]["emission"], 0.0)
        np.testing.assert_allclose(geometry["rgba"], [1.0, 0.72, 0.24, 1.0], atol=1e-6)

    def test_landmark_observation_and_sensor_pose_use_actual_thorax_state(self) -> None:
        state = self.runtime.get_state()
        environment = state["environment"]
        observation = environment["landmark"]
        pose = environment["sensor_pose"]
        position = self.runtime._sim.mj_data.xpos[self.runtime._reader.thorax_id]
        rotation = self.runtime._sim.mj_data.xmat[self.runtime._reader.thorax_id].reshape(3, 3)
        np.testing.assert_allclose(pose["origin_xyz_mm"], position, rtol=0.0, atol=0.0)
        np.testing.assert_allclose(
            pose["rotation_world_from_sensor"], rotation, rtol=0.0, atol=0.0
        )
        self.assertEqual(pose["mount"], "thorax_center_proxy")
        self.assertFalse(pose["calibrated_eye_pose"])
        np.testing.assert_allclose(observation["fly_xyz_mm"], position, rtol=0.0, atol=0.0)
        self.assertEqual(observation["config"], self.config.to_record())
        self.assertEqual(observation["source"], "geometry_derived_luminance_proxy")
        self.assertFalse(observation["calibrated_fly_optics"])
        self.assertFalse(observation["reward"])
        self.assertFalse(observation["plasticity"])

    def test_close_and_overview_frames_publish_at_one_shared_interval(self) -> None:
        close_frame, close_id = self.runtime.get_frame_snapshot()
        arena_frame, arena_id = self.runtime.get_arena_frame_snapshot()
        self.assertGreater(len(close_frame or b""), 10_000)
        self.assertGreater(len(arena_frame or b""), 10_000)
        self.assertEqual(close_id, 1)
        self.assertEqual(arena_id, 1)
        self.runtime._publish_frame(force=False)
        next_close_id = self.runtime.get_frame_snapshot()[1]
        next_arena_id = self.runtime.get_arena_frame_snapshot()[1]
        self.assertIn(next_close_id - close_id, (0, 1))
        self.assertEqual(next_close_id - close_id, next_arena_id - arena_id)

    def test_state_getter_cannot_mutate_environment(self) -> None:
        returned = self.runtime.get_state()
        returned["environment"]["geometry"]["center_xyz_mm"][0] = 999.0
        self.assertEqual(
            self.runtime.get_state()["environment"]["geometry"]["center_xyz_mm"][0],
            12.0,
        )


class LandmarkSelectionTests(unittest.TestCase):
    def test_empty_environment_preserves_flat_ground_default(self) -> None:
        self.assertIsNone(landmark_from_environment(""))
        runtime = FlyRuntime()
        self.assertEqual(runtime.get_state()["environment"]["name"], "flat_ground")
        self.assertIsNone(runtime.get_state()["environment"]["landmark"])
        self.assertEqual(runtime.get_arena_frame_snapshot(), (None, 0))

    def test_landmark_is_the_only_nonempty_arena_value(self) -> None:
        config = landmark_from_environment(" Landmark ")
        self.assertEqual(config, LandmarkConfig(id="beacon"))
        for invalid in ("flat", "beacon", "1", "landmark,other"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                landmark_from_environment(invalid)


if __name__ == "__main__":
    unittest.main()
