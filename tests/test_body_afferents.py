"""Contract checks for the declared body-to-brain afferent mapping.

Synthetic annotation frames stand in for annotations.feather; the full graph
is never built here.  One bounded FlyGym check measures real body quantities.
"""

from __future__ import annotations

import importlib.util
import math
import unittest

import numpy as np

from flybrain.body_afferents import (
    BodyAfferentMap,
    BodyAfferentSample,
    MOVEMENT_WEIGHT,
    POSITION_WEIGHT,
    current_for_rate,
    isolated_rate_hz,
)


HAS_PANDAS = importlib.util.find_spec("pandas") is not None
HAS_FLYGYM = importlib.util.find_spec("flygym") is not None


def sample(angle=180.0, velocity=0.0, load=0.0, contact=False) -> BodyAfferentSample:
    return BodyAfferentSample(
        femur_tibia_angle_deg=np.full(6, angle),
        femur_tibia_velocity_deg_s=np.full(6, velocity),
        leg_load_fraction=np.full(6, load),
        leg_contact=np.full(6, contact),
    )


def synthetic_frame():
    """Dict-of-columns frame; the map accepts this or a pandas DataFrame."""
    rows = [
        # bodyId, class, subclass, entryNerve, somaSide, rootSide
        (1, "mechanosensory_proprioceptive", "chordotonal organ", "ProLN", None, "L"),
        (2, "mechanosensory_proprioceptive", "chordotonal organ", "ProLN", None, "L"),
        (3, "mechanosensory_proprioceptive", "campaniform sensilla", "MesoLN", None, "R"),
        (4, "mechanosensory_tactile", "mechanosensory bristle", "MetaLN", None, "R"),
        (5, "mechanosensory_tactile", "leg", "MetaLN", "L", "R"),  # somaSide wins
        (6, "mechanosensory_proprioceptive", "hair plate", "MesoLN", None, "L"),
        (7, "mechanosensory_proprioceptive", "campaniform sensilla", "ADMN", None, "L"),
        (8, "mechanosensory_proprioceptive", "leg", "ProLN", None, "R"),
        (9, "mechanosensory_proprioceptive", "chordotonal organ", "ProLN", None, None),
        (10, "Kenyon_Cell", None, None, "L", None),
        (11, "mechanosensory_tactile", "notum", "PDMN", None, "R"),
    ]
    names = ["bodyId", "class", "subclass", "entryNerve", "somaSide", "rootSide"]
    return {name: [row[i] for row in rows] for i, name in enumerate(names)}


class RateRelationTests(unittest.TestCase):
    def test_current_inverts_declared_rate_relation(self):
        for rate in (5.0, 20.0, 100.0, 300.0):
            current = float(current_for_rate(rate))
            self.assertGreater(current, 7.0)
            self.assertAlmostEqual(isolated_rate_hz(current), rate, places=9)
        self.assertEqual(float(current_for_rate(0.0)), 0.0)
        self.assertEqual(isolated_rate_hz(7.0), 0.0)

    def test_rate_bounds_are_enforced(self):
        for bad in (-1.0, math.nan, 1000.0 / 2.2):
            with self.assertRaises(ValueError):
                current_for_rate(bad)


class BodyAfferentMapTests(unittest.TestCase):
    def setUp(self):
        # Graph order deliberately differs from bodyId order and includes an
        # unannotated neuron.
        self.ids = np.array([11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 42], dtype=np.int64)
        self.map = BodyAfferentMap(self.ids, synthetic_frame(), peak_rate_hz=100.0)

    def index_of(self, body_id):
        return int(np.flatnonzero(self.ids == body_id)[0])

    def test_populations_follow_annotation_fields_only(self):
        expected = {
            "lf:chordotonal": sorted([self.index_of(1), self.index_of(2)]),
            "lh:tactile": [self.index_of(5)],
            "rh:tactile": [self.index_of(4)],
            "rm:campaniform": [self.index_of(3)],
        }
        self.assertEqual({k: v.tolist() for k, v in self.map.populations.items()}, expected)
        self.assertEqual(self.map.candidate_count, 10)
        self.assertEqual(self.map.mapped_count, 5)
        self.assertEqual(sum(self.map.unmapped.values()), 5)
        reasons = "\n".join(self.map.unmapped)
        self.assertIn("hair plate via MesoLN: joint excursion reference unavailable", reasons)
        self.assertIn("via ADMN: not a leg nerve", reasons)
        self.assertIn("leg via ProLN: organ not identified", reasons)
        self.assertIn("chordotonal organ via ProLN: no side", reasons)
        self.assertIn("mechanosensory_tactile/notum via PDMN: not a leg nerve", reasons)

    def test_current_vector_contract(self):
        current = self.map.current(sample())
        self.assertEqual(current.dtype, np.float32)
        self.assertEqual(current.shape, (12,))
        self.assertTrue(current.flags.c_contiguous)
        self.assertTrue(np.isfinite(current).all())
        self.assertIsNot(current, self.map.current(sample()))

    def test_straight_still_unloaded_leg_drives_only_position_cells(self):
        current = self.map.current(sample(angle=180.0))
        expected = float(current_for_rate(100.0 * POSITION_WEIGHT))
        for body_id in (1, 2):
            self.assertAlmostEqual(float(current[self.index_of(body_id)]), expected, places=5)
        for body_id in (3, 4, 5, 6, 7, 8, 9, 10, 11, 42):
            self.assertEqual(float(current[self.index_of(body_id)]), 0.0)

    def test_chordotonal_null_angle_and_movement_weighting(self):
        still = self.map.current(sample(angle=90.0))
        self.assertEqual(float(still[self.index_of(1)]), 0.0)
        moving = self.map.current(sample(angle=90.0, velocity=-360.0))
        self.assertAlmostEqual(
            float(moving[self.index_of(1)]), float(current_for_rate(100.0 * MOVEMENT_WEIGHT)), places=5
        )
        fast = self.map.current(sample(angle=0.0, velocity=5000.0))
        self.assertAlmostEqual(float(fast[self.index_of(2)]), float(current_for_rate(100.0)), places=5)

    def test_load_and_contact_channels(self):
        loaded = self.map.current(sample(load=0.25, contact=True))
        self.assertAlmostEqual(float(loaded[self.index_of(3)]), float(current_for_rate(25.0)), places=5)
        self.assertAlmostEqual(float(loaded[self.index_of(4)]), float(current_for_rate(100.0)), places=5)
        self.assertAlmostEqual(float(loaded[self.index_of(5)]), float(current_for_rate(100.0)), places=5)
        saturated = self.map.current(sample(load=3.0, contact=True))
        self.assertAlmostEqual(float(saturated[self.index_of(3)]), float(current_for_rate(100.0)), places=5)

    def test_per_leg_selectivity(self):
        contact = np.zeros(6, dtype=bool)
        contact[2] = True  # lh only
        current = self.map.current(
            BodyAfferentSample(np.full(6, 90.0), np.zeros(6), np.zeros(6), contact)
        )
        self.assertGreater(float(current[self.index_of(5)]), 7.0)
        self.assertEqual(float(current[self.index_of(4)]), 0.0)

    def test_invalid_samples_and_construction_are_rejected(self):
        with self.assertRaises(ValueError):
            self.map.current(BodyAfferentSample(np.zeros(5), np.zeros(6), np.zeros(6), np.zeros(6, bool)))
        with self.assertRaises(ValueError):
            self.map.current(sample(load=-0.1))
        with self.assertRaises(ValueError):
            self.map.current(sample(velocity=math.inf))
        with self.assertRaises(ValueError):
            BodyAfferentMap(np.array([1, 1]), synthetic_frame())
        with self.assertRaises(ValueError):
            BodyAfferentMap(self.ids, synthetic_frame(), peak_rate_hz=0.0)

    @unittest.skipUnless(HAS_PANDAS, "pandas frame input requires pandas")
    def test_pandas_frame_matches_dict_frame(self):
        import pandas as pd

        mapping = BodyAfferentMap(self.ids, pd.DataFrame(synthetic_frame()))
        self.assertEqual(
            {k: v.tolist() for k, v in mapping.populations.items()},
            {k: v.tolist() for k, v in self.map.populations.items()},
        )
        self.assertEqual(mapping.unmapped, self.map.unmapped)

    def test_summary_accounts_for_every_candidate(self):
        summary = self.map.summary()
        self.assertEqual(summary["mapped_count"] + summary["unmapped_count"], summary["candidate_count"])
        self.assertEqual(sum(summary["populations"].values()), summary["mapped_count"])
        self.assertEqual(sum(c["cells"] for c in summary["channels"].values()), summary["mapped_count"])
        self.assertAlmostEqual(summary["peak_current"], float(current_for_rate(100.0)))


@unittest.skipUnless(HAS_FLYGYM, "FlyGym body reader requires the body runtime")
class FlyGymBodyAfferentReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from flygym import Simulation
        from flygym.anatomy import ContactBodiesPreset
        from flygym.compose import FlatGroundWorld
        from flygym.utils.math import Rotation3D
        from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly

        from flybrain.body_afferents import FlyGymBodyAfferentReader
        from flybrain.controller import FastObservationReader

        cls.fly = make_locomotion_fly(name="afferent_test", add_adhesion=True, colorize=False)
        world = FlatGroundWorld()
        world.add_fly(
            cls.fly, [0, 0, 0.8], Rotation3D("quat", [1, 0, 0, 0]),
            bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
            add_ground_contact_sensors=False,
        )
        cls.sim = Simulation(world)
        cls.reader = FastObservationReader(cls.sim, cls.fly)
        cls.body_reader = FlyGymBodyAfferentReader(cls.sim, cls.fly)
        cls.reader.apply(PreprogrammedSteps().default_pose, np.ones(6, dtype=bool))
        cls.sim.warmup()

    def settle(self, adhesion: float):
        from flygym_demo.complex_terrain import PreprogrammedSteps

        self.sim.reset()
        self.reader.apply(PreprogrammedSteps().default_pose, np.full(6, adhesion))
        self.sim.warmup()
        for _ in range(2000):
            self.sim.step()
        measured = self.body_reader.read()
        measured.validate()
        return measured

    def test_standing_legs_carry_body_weight_without_adhesion(self):
        measured = self.settle(adhesion=0.0)
        self.assertTrue(np.all((measured.femur_tibia_angle_deg > 0) & (measured.femur_tibia_angle_deg < 180)))
        self.assertTrue(np.all(measured.leg_load_fraction > 0))
        self.assertTrue(bool(measured.leg_contact.all()))
        self.assertAlmostEqual(float(measured.leg_load_fraction.sum()), 1.0, delta=0.05)
        self.assertGreater(self.body_reader.body_weight, 0.0)

    def test_adhesion_actuators_add_load_beyond_body_weight(self):
        measured = self.settle(adhesion=1.0)
        self.assertGreater(float(measured.leg_load_fraction.sum()), 1.5)
