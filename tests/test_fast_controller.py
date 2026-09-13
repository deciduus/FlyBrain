from __future__ import annotations

import unittest

import numpy as np

from flybrain.controller import FastHybridTurningController, FastObservationReader
from flygym import Simulation
from flygym.anatomy import ContactBodiesPreset
from flygym.compose import FlatGroundWorld
from flygym.utils.math import Rotation3D
from flygym_demo.complex_terrain import (
    HybridControllerObservation,
    HybridTurningController,
    PreprogrammedSteps,
    make_locomotion_fly,
)


class FastControllerTests(unittest.TestCase):
    def test_outputs_and_internal_state_match_upstream(self):
        steps = PreprogrammedSteps()
        reference = HybridTurningController(
            timestep=1e-4, preprogrammed_steps=steps
        )
        fast = FastHybridTurningController(1e-4, steps)
        reference.reset(seed=19)
        fast.reset(seed=19)
        rng = np.random.RandomState(23)
        signals = (
            np.array([0.0, 0.0]),
            np.array([1.0, 1.0]),
            np.array([0.4, 1.2]),
            np.array([1.2, 0.4]),
            np.array([-0.6, 0.8]),
        )
        max_angle_error = 0.0
        for step_idx in range(600):
            thorax_z = float(rng.uniform(0.8, 1.4))
            tarsus_z = thorax_z - rng.uniform(0.0, 0.8, size=6)
            # Exercise retraction selection on a deterministic subset.
            if step_idx % 17 == 0:
                tarsus_z[step_idx % 6] -= 0.6
            forces = rng.normal(0.0, 1.2, size=(6, 3, 3))
            heading = rng.normal(size=3)
            heading /= np.linalg.norm(heading)
            signal = signals[step_idx % len(signals)]
            observation = HybridControllerObservation(
                thorax_z=thorax_z,
                tarsus5_z=tarsus_z,
                stumbling_contact_forces=forces,
                fly_heading=heading,
            )
            expected = reference.step(signal, observation)
            actual_angles, actual_adhesion = fast.step(
                signal, thorax_z, tarsus_z, forces, heading
            )
            max_angle_error = max(
                max_angle_error,
                float(np.max(np.abs(expected.joint_angles - actual_angles))),
            )
            np.testing.assert_array_equal(expected.adhesion_onoff, actual_adhesion)

        self.assertLess(max_angle_error, 2e-12)
        np.testing.assert_allclose(
            reference.cpg_network.curr_phases, fast.phases, rtol=0, atol=2e-12
        )
        np.testing.assert_allclose(
            reference.cpg_network.curr_magnitudes,
            fast.magnitudes,
            rtol=0,
            atol=2e-12,
        )
        np.testing.assert_allclose(
            reference.retraction_correction, fast.retraction, rtol=0, atol=2e-12
        )
        np.testing.assert_allclose(
            reference.stumbling_correction, fast.stumbling, rtol=0, atol=2e-12
        )
        np.testing.assert_array_equal(
            reference.retraction_persistence_counter, fast.persistence
        )

    def test_cached_observation_matches_upstream(self):
        fly = make_locomotion_fly(
            name="observation_test", add_adhesion=True, colorize=False
        )
        world = FlatGroundWorld()
        world.add_fly(
            fly,
            [0, 0, 0.8],
            Rotation3D("quat", [1, 0, 0, 0]),
            bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
            add_ground_contact_sensors=False,
        )
        sim = Simulation(world)
        sim.warmup()
        reader = FastObservationReader(sim, fly)
        for _ in range(5):
            expected = HybridControllerObservation.from_sim(sim, fly.name)
            thorax_z, tarsus_z, forces, heading = reader.read()
            self.assertEqual(expected.thorax_z, thorax_z)
            np.testing.assert_allclose(expected.tarsus5_z, tarsus_z, rtol=0, atol=0)
            np.testing.assert_allclose(
                expected.stumbling_contact_forces, forces, rtol=0, atol=1e-12
            )
            np.testing.assert_allclose(expected.fly_heading, heading, rtol=0, atol=0)
            for _ in range(20):
                sim.step()


if __name__ == "__main__":
    unittest.main()
