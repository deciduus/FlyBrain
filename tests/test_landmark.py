from __future__ import annotations

import json
import math
import unittest

from flybrain.landmark import CylindricalLandmark, LandmarkConfig, SOURCE_LABEL


class LandmarkConfigTests(unittest.TestCase):
    def test_defaults_are_immutable_and_provenance_is_serializable(self) -> None:
        config = LandmarkConfig("beacon")
        self.assertEqual(config.center_xyz_mm, (12.0, 8.0, 1.5))
        self.assertEqual(config.radius_mm, 0.75)
        self.assertEqual(config.height_mm, 3.0)
        with self.assertRaises(AttributeError):
            config.intensity = 0.5  # type: ignore[misc]
        restored = LandmarkConfig.from_dict(config.to_record())
        self.assertEqual(restored, config)

    def test_rejects_invalid_or_unknown_fields(self) -> None:
        cases = [
            {"id": "", "center_xyz_mm": [0, 0, 0]},
            {"id": "x", "radius_mm": 0},
            {"id": "x", "height_mm": -1},
            {"id": "x", "intensity": 1.1},
            {"id": "x", "enabled": 1},
            {"id": "x", "center_xyz_mm": [0, 0]},
            {"id": "x", "center_xyz_mm": [0, 0, float("nan")]},
            {"id": "x", "unexpected": True},
        ]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                LandmarkConfig.from_dict(value)


class LandmarkGeometryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.landmark = CylindricalLandmark(
            LandmarkConfig("beacon", center_xyz_mm=(0.0, 0.0, 1.5), radius_mm=1.0, height_mm=3.0)
        )

    def test_cardinal_bearings_are_positive_left_and_heading_relative(self) -> None:
        north = self.landmark.sense((0.0, -1.0, 0.0), 0.0)
        self.assertAlmostEqual(north.absolute_bearing_rad, math.pi / 2)
        self.assertAlmostEqual(north.relative_azimuth_rad, math.pi / 2)
        east = self.landmark.sense((-1.0, 0.0, 0.0), 0.0)
        self.assertAlmostEqual(east.absolute_bearing_rad, 0.0)
        self.assertAlmostEqual(east.relative_azimuth_rad, 0.0)
        heading_left = self.landmark.sense((0.0, -1.0, 0.0), math.pi / 2)
        self.assertAlmostEqual(heading_left.relative_azimuth_rad, 0.0)

    def test_geometry_and_angular_quantities(self) -> None:
        observation = self.landmark.sense((3.0, 4.0, 0.5), 0.0)
        self.assertAlmostEqual(observation.horizontal_distance_mm, 5.0)
        self.assertAlmostEqual(observation.angular_half_width_rad, math.asin(1.0 / 5.0))
        self.assertAlmostEqual(observation.elevation_rad, math.atan2(1.0, 5.0))
        self.assertFalse(observation.inside_radius)
        self.assertTrue(observation.visible)
        self.assertEqual(observation.source, SOURCE_LABEL)
        self.assertFalse(observation.calibrated_fly_optics)
        self.assertFalse(observation.reward)
        self.assertFalse(observation.plasticity)
        json.loads(observation.to_json())

    def test_translation_and_rotation_invariance(self) -> None:
        base = self.landmark.sense((3.0, 4.0, 0.5), 0.0)
        shifted = CylindricalLandmark(
            LandmarkConfig("beacon", center_xyz_mm=(10.0, 11.0, 2.5), radius_mm=1.0, height_mm=3.0)
        ).sense((13.0, 15.0, 1.5), 0.0)
        self.assertAlmostEqual(shifted.absolute_bearing_rad, base.absolute_bearing_rad)
        self.assertAlmostEqual(shifted.horizontal_distance_mm, base.horizontal_distance_mm)
        self.assertAlmostEqual(shifted.elevation_rad, base.elevation_rad)
        rotated = self.landmark.sense((-4.0, 3.0, 0.5), math.pi / 2)
        self.assertAlmostEqual(rotated.relative_azimuth_rad, base.relative_azimuth_rad)

    def test_coincident_xy_has_no_invented_bearing(self) -> None:
        observation = self.landmark.sense((0.0, 0.0, 1.5), 1.2)
        self.assertIsNone(observation.absolute_bearing_rad)
        self.assertIsNone(observation.relative_azimuth_rad)
        self.assertEqual(observation.horizontal_distance_mm, 0.0)
        self.assertAlmostEqual(observation.angular_half_width_rad, math.pi / 2)
        self.assertAlmostEqual(observation.elevation_rad, 0.0)
        self.assertTrue(observation.inside_radius)

    def test_disabled_landmark_has_zero_proxy_but_keeps_geometry(self) -> None:
        landmark = CylindricalLandmark(LandmarkConfig("off", enabled=False, intensity=0.8))
        observation = landmark.sense((0.0, 0.0, 0.0), 0.0)
        self.assertFalse(observation.visible)
        self.assertEqual(observation.luminance_proxy, 0.0)
        self.assertEqual(observation.config["id"], "off")


if __name__ == "__main__":
    unittest.main()
