import copy
import math
import unittest

import numpy as np

from flybrain.landmark import CylindricalLandmark, LandmarkConfig
from flybrain.landmark_vision import cylinder_hits, retinal_rays, sample_landmark


def environment():
    config = LandmarkConfig("test", center_xyz_mm=(4, 0, 1), radius_mm=1, height_mm=2)
    return {"name": "landmark_arena", "landmark": CylindricalLandmark(config).sense([0, 0, 1], 0).to_record(),
            "sensor_pose": {"origin_xyz_mm": [0, 0, 1], "rotation_world_from_sensor": np.eye(3).tolist(), "mount": "thorax_center_proxy"},
            "geometry": {"verified_matches_config": True, "center_xyz_mm": [4, 0, 1], "radius_mm": 1, "height_mm": 2}}


class LandmarkVisionTests(unittest.TestCase):
    def test_known_front_side_and_cap_intersections(self):
        config = LandmarkConfig("test", center_xyz_mm=(4, 0, 1), radius_mm=1, height_mm=2)
        distances = cylinder_hits([0, 0, 1], [[1, 0, 0], [-1, 0, 0], [0, 1, 0]], config)
        self.assertAlmostEqual(distances[0], 3)
        self.assertTrue(np.isinf(distances[1:]).all())
        self.assertAlmostEqual(cylinder_hits([4, 0, 4], [[0, 0, -1]], config)[0], 2)
        self.assertTrue(np.isinf(cylinder_hits([0, 0, 4], [[1, 0, 0]], config)[0]))

    def test_retinal_camera_cardinals_and_body_rotation(self):
        rays = retinal_rays(np.array([[.5, .5], [.25, .5], [.75, .5], [.5, 0]]))
        np.testing.assert_allclose(rays, [[1,0,0],[0,1,0],[0,-1,0],[0,0,1]], atol=1e-12)
        scene = environment()
        luminance, record = sample_landmark(np.array([[.5,.5],[.75,.5]]), scene)
        np.testing.assert_array_equal(luminance, [1,0])
        self.assertEqual(record["hit_receptors"], 1)
        scene["sensor_pose"]["rotation_world_from_sensor"] = [[0,-1,0],[1,0,0],[0,0,1]]
        changed, _ = sample_landmark(np.array([[.5,.5],[.75,.5]]), scene)
        np.testing.assert_array_equal(changed, [0,1])

    def test_geometry_change_and_light_off_cannot_leave_stale_input(self):
        scene = environment()
        scene["landmark"]["config"]["enabled"] = False
        luminance, record = sample_landmark(np.array([[.5,.5]]), scene, background=.1)
        self.assertAlmostEqual(float(luminance[0]), .1)
        self.assertEqual(record["hit_receptors"], 0)
        scene["geometry"]["radius_mm"] = 2
        with self.assertRaisesRegex(ValueError, "differs"):
            sample_landmark(np.array([[.5,.5]]), scene)

    def test_invalid_pose_and_missing_arena_fail_instead_of_inventing_vision(self):
        with self.assertRaises(ValueError):
            sample_landmark(np.array([[.5,.5]]), {})
        scene = environment()
        scene["sensor_pose"]["rotation_world_from_sensor"] = [[1,0,0],[0,2,0],[0,0,1]]
        with self.assertRaisesRegex(ValueError, "proper rotation"):
            sample_landmark(np.array([[.5,.5]]), scene)
        with self.assertRaises(ValueError):
            cylinder_hits([0,0,0], [[0,0,0]], LandmarkConfig("test"))


if __name__ == "__main__":
    unittest.main()
