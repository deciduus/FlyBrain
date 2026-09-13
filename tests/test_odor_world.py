import math
import unittest
from pathlib import Path

import numpy as np

from flybrain.odor_world import (
    ODORANT_RECEPTORS, OdorSource, ReceptorIndex, current_for_rate, load_plan,
    rate_for_concentration, rate_for_current, sample_odor,
)


ROOT = Path(__file__).resolve().parents[1]


def receptor_index():
    # Synthetic annotation columns: two DA1 cells per side plus one of unknown
    # side, two V cells, one palp ORN (excluded), one Kenyon cell, one blank.
    types = np.array(["ORN_DA1", "ORN_DA1", "ORN_DA1", "ORN_DA1", "ORN_DA1",
                      "ORN_V", "ORN_V", "ORN_VA7l", "KCg-m", ""])
    sides = np.array(["L", "L", "R", "R", "unknown", "L", "R", "L", "R", "unknown"])
    nerves = np.array(["AN"] * 7 + ["MxLbN", "", ""])
    return ReceptorIndex(types, sides, nerves)


def pose(left, right):
    return {"antennae": {"left_xyz_mm": left, "right_xyz_mm": right, "mount": "test"}}


class PlumeTests(unittest.TestCase):
    def test_steady_point_source_falls_as_inverse_distance_and_clamps(self):
        source = OdorSource("s", "cis_vaccenyl_acetate", (0, 0, 0), emission_rate=2.0,
                            diffusivity_mm2_s=0.5, source_radius_mm=1.0)
        c = source.concentration(np.array([[2, 0, 0], [4, 0, 0], [0.1, 0, 0]]))
        self.assertAlmostEqual(c[0], 2.0 / (4 * math.pi * 0.5 * 2))
        self.assertAlmostEqual(c[0] / c[1], 2.0)
        self.assertAlmostEqual(c[2], 2.0 / (4 * math.pi * 0.5 * 1.0))
        self.assertEqual(source.concentration(np.zeros((1, 3))).shape, (1,))
        disabled = OdorSource("s", "cis_vaccenyl_acetate", (0, 0, 0), enabled=False)
        np.testing.assert_array_equal(disabled.concentration(np.array([[2, 0, 0]])), [0.0])

    def test_source_validation(self):
        with self.assertRaisesRegex(ValueError, "receptor mapping"):
            OdorSource("s", "ethyl_butyrate", (0, 0, 0))
        with self.assertRaises(ValueError):
            OdorSource("s", "carbon_dioxide", (0, 0))
        with self.assertRaises(ValueError):
            OdorSource("s", "carbon_dioxide", (0, 0, 0), diffusivity_mm2_s=0)
        with self.assertRaisesRegex(ValueError, "unknown fields"):
            OdorSource.from_dict({"id": "s", "odorant": "carbon_dioxide", "center_xyz_mm": [0, 0, 0], "wind": 1})
        restored = OdorSource.from_dict(OdorSource("s", "carbon_dioxide", (1, 2, 3)).to_record())
        self.assertEqual(restored.center_xyz_mm, (1.0, 2.0, 3.0))


class TransductionTests(unittest.TestCase):
    def test_current_inverts_isolated_cell_rate_and_matches_probe_anchor(self):
        self.assertAlmostEqual(rate_for_current(15.0), 68.0, delta=0.5)
        for rate in (10.0, 38.0, 68.0, 133.0, 200.0):
            self.assertAlmostEqual(rate_for_current(current_for_rate(rate)), rate, places=9)
        self.assertAlmostEqual(current_for_rate(10.0), 7.05, delta=0.01)
        self.assertAlmostEqual(current_for_rate(200.0), 53.58, delta=0.01)
        self.assertEqual(rate_for_current(7.0), 0.0)

    def test_subthreshold_floor_is_linear_and_continuous(self):
        floor = current_for_rate(10.0)
        self.assertEqual(current_for_rate(0.0), 0.0)
        self.assertAlmostEqual(current_for_rate(5.0), floor / 2)
        self.assertAlmostEqual(current_for_rate(10.0 - 1e-9), floor, places=6)
        self.assertEqual(rate_for_current(current_for_rate(5.0)), 0.0)
        with self.assertRaises(ValueError):
            current_for_rate(250.0)

    def test_binding_curve_saturates_at_source_rate_range(self):
        self.assertEqual(rate_for_concentration(0.0, 0.01), 0.0)
        self.assertAlmostEqual(rate_for_concentration(0.01, 0.01), 100.0)
        self.assertLess(rate_for_concentration(1e6, 0.01), 200.0)
        with self.assertRaises(ValueError):
            rate_for_concentration(1.0, 0.0)


class ReceptorIndexTests(unittest.TestCase):
    def test_indices_follow_annotation_columns_only(self):
        index = receptor_index()
        self.assertEqual(index.types, ["ORN_DA1", "ORN_V"])
        self.assertEqual(index.counts("ORN_DA1"), {"L": 2, "R": 2, "unknown": 1})
        np.testing.assert_array_equal(index.indices("ORN_V", "R"), [6])
        self.assertEqual(index.palp_excluded_count, 1)
        self.assertEqual(index.orn_count, 8)
        self.assertEqual(index.missing_mapped_types(), [])
        with self.assertRaises(KeyError):
            index.indices("ORN_VA7l", "L")
        with self.assertRaises(ValueError):
            ReceptorIndex(np.array(["ORN_DA1"]), np.array(["L", "R"]), np.array(["AN"]))


class SampleOdorTests(unittest.TestCase):
    def test_bilateral_currents_land_on_the_right_cells(self):
        index = receptor_index()
        source = OdorSource("cva", "cis_vaccenyl_acetate", (10, 0, 0), emission_rate=1.0, diffusivity_mm2_s=1.0)
        current, record = sample_odor([source], pose([9, 0, 0], [5, 0, 0]), index, {"cis_vaccenyl_acetate": 0.01})
        self.assertEqual(current.dtype, np.float32)
        self.assertEqual(current.shape, (10,))
        self.assertTrue(current.flags.c_contiguous)
        left, right = current[0], current[2]
        self.assertGreater(left, right)
        self.assertGreater(right, 0.0)
        self.assertEqual(current[0], current[1])
        self.assertTrue(right < current[4] < left)
        np.testing.assert_array_equal(current[5:], 0.0)
        glom = record["glomeruli"]["ORN_DA1"]
        self.assertAlmostEqual(glom["concentration"]["L"], 1.0 / (4 * math.pi))
        self.assertAlmostEqual(current[0], current_for_rate(glom["rate_hz"]["L"]), places=5)
        self.assertEqual(record["driven_cells"], 5)
        self.assertEqual(record["palp_orn_excluded"], 1)
        self.assertEqual(record["sources"][0]["distance_left_mm"], 1.0)

    def test_disabled_or_absent_sources_leave_no_current(self):
        index = receptor_index()
        co2 = OdorSource("co2", "carbon_dioxide", (1, 0, 0), enabled=False)
        current, record = sample_odor([co2], pose([0, 0, 0], [0, 1, 0]), index, {"carbon_dioxide": 0.01})
        np.testing.assert_array_equal(current, 0.0)
        self.assertEqual(record["glomeruli"]["ORN_V"]["rate_hz"]["L"], 0.0)
        current, record = sample_odor([], pose([0, 0, 0], [0, 1, 0]), index, {})
        np.testing.assert_array_equal(current, 0.0)
        self.assertEqual(record["glomeruli"], {})

    def test_same_odorant_sources_superpose_and_types_missing_from_graph_are_reported(self):
        index = receptor_index()
        a = OdorSource("a", "carbon_dioxide", (0, 0, 0), diffusivity_mm2_s=1.0)
        b = OdorSource("b", "carbon_dioxide", (0, 0, 0), diffusivity_mm2_s=1.0)
        one, _ = sample_odor([a], pose([3, 0, 0], [0, 3, 0]), index, {"carbon_dioxide": 0.5})
        two, record = sample_odor([a, b], pose([3, 0, 0], [0, 3, 0]), index, {"carbon_dioxide": 0.5})
        self.assertGreater(two[5], one[5])
        c = 1.0 / (4 * math.pi * 3)
        self.assertAlmostEqual(record["glomeruli"]["ORN_V"]["concentration"]["L"], 2 * c)
        small = ReceptorIndex(np.array(["KCg-m"]), np.array(["R"]), np.array([""]))
        current, record = sample_odor([a], pose([3, 0, 0], [0, 3, 0]), small, {"carbon_dioxide": 0.5})
        self.assertEqual(record["glomeruli"]["ORN_V"], {"present_in_graph": False})
        self.assertEqual(small.missing_mapped_types(), ["ORN_DA1", "ORN_V"])

    def test_invalid_pose_or_missing_half_max_fails_instead_of_inventing_odor(self):
        index = receptor_index()
        source = OdorSource("a", "carbon_dioxide", (0, 0, 0))
        with self.assertRaisesRegex(ValueError, "antennae"):
            sample_odor([source], {"origin_xyz_mm": [0, 0, 0]}, index, {"carbon_dioxide": 0.01})
        with self.assertRaises(ValueError):
            sample_odor([source], pose([0, 0], [0, 0, 0]), index, {"carbon_dioxide": 0.01})
        with self.assertRaisesRegex(ValueError, "half_max"):
            sample_odor([source], pose([1, 0, 0], [0, 1, 0]), index, {})
        with self.assertRaises(ValueError):
            sample_odor([source, source], pose([1, 0, 0], [0, 1, 0]), index, {"carbon_dioxide": 0.01})


class PlanTests(unittest.TestCase):
    def test_declared_plan_loads_and_names_only_mapped_odorants(self):
        sources, half_max = load_plan(ROOT / "benchmarks" / "odor-world.json")
        self.assertEqual([source.odorant for source in sources], ["cis_vaccenyl_acetate", "carbon_dioxide"])
        self.assertEqual(set(half_max), set(ODORANT_RECEPTORS))
        self.assertTrue(all(value > 0 for value in half_max.values()))


if __name__ == "__main__":
    unittest.main()
