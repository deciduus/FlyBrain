from __future__ import annotations

import json
import math
import unittest

import numpy as np

from flybrain.controller import FastHybridTurningController, FastObservationReader
from flybrain.observations import LEG_IDS, SimulatorStateObserver
from flybrain.runtime import FlyRuntime
from flygym import Simulation
from flygym.anatomy import ContactBodiesPreset
from flygym.compose import FlatGroundWorld
from flygym.utils.math import Rotation3D
from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly


class SimulatorStateObserverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fly = make_locomotion_fly(
            name="observer_test", add_adhesion=True, colorize=False
        )
        world = FlatGroundWorld()
        world.add_fly(
            cls.fly,
            [0, 0, 0.8],
            Rotation3D("quat", [1, 0, 0, 0]),
            bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
            add_ground_contact_sensors=False,
        )
        cls.sim = Simulation(world)
        cls.steps = PreprogrammedSteps()
        cls.controller = FastHybridTurningController(cls.sim.timestep, cls.steps)
        cls.reader = FastObservationReader(cls.sim, cls.fly)
        # Compile with the real observation layout, matching runtime startup.
        cls.controller.step(np.array([1.0, 1.0]), *cls.reader.read())
        cls.observer = SimulatorStateObserver(
            cls.sim, cls.fly, cls.reader, cls.controller
        )

    def setUp(self) -> None:
        self.sim.reset()
        self.controller.reset(seed=0)
        self.reader.apply(self.steps.default_pose, np.ones(6, dtype=bool))
        self.sim.warmup()
        self.observer.begin_trial()

    def test_exact_model_signals_and_reset_posture(self) -> None:
        sample = self.observer.sample(0.0, force=True)
        data = self.sim.mj_data
        direct_rotation = data.xmat[self.reader.thorax_id].reshape(3, 3)
        direct_tilt = math.degrees(
            math.acos(float(np.clip(direct_rotation[2, 2], -1.0, 1.0)))
        )

        self.assertEqual([leg["id"] for leg in sample["legs"]], list(LEG_IDS))
        self.assertEqual(sample["source"], "simulator_state")
        self.assertIs(sample["learning_active"], False)
        self.assertAlmostEqual(sample["body_tilt_deg"], direct_tilt, places=14)
        self.assertEqual(
            sample["body_height_mm"], float(data.xpos[self.reader.thorax_id, 2])
        )
        self.assertLess(sample["body_tilt_deg"], 10.0)
        self.assertGreater(sample["body_height_mm"], 0.0)

        for index, leg in enumerate(sample["legs"]):
            self.assertEqual(
                leg["joint_angle_rad"],
                float(data.qpos[self.observer._qpos_addresses[index]]),
            )
            self.assertEqual(
                leg["joint_velocity_rad_s"],
                float(data.qvel[self.observer._qvel_addresses[index]]),
            )
            self.assertEqual(
                leg["target_angle_rad"],
                float(data.ctrl[self.observer._position_actuator_ids[index]]),
            )
            self.assertEqual(
                leg["grip_command"],
                bool(data.ctrl[self.observer._adhesion_actuator_ids[index]]),
            )
            self.assertEqual(
                leg["retraction_correction"], float(self.controller.retraction[index])
            )
            self.assertEqual(
                leg["stumbling_correction"], float(self.controller.stumbling[index])
            )
        json.dumps(sample, allow_nan=False)

    def test_sampling_is_read_only_and_rate_limited_in_simulated_time(self) -> None:
        data_before = {
            "time": float(self.sim.mj_data.time),
            "qpos": self.sim.mj_data.qpos.copy(),
            "qvel": self.sim.mj_data.qvel.copy(),
            "ctrl": self.sim.mj_data.ctrl.copy(),
            "phases": self.controller.phases.copy(),
            "magnitudes": self.controller.magnitudes.copy(),
            "retraction": self.controller.retraction.copy(),
            "stumbling": self.controller.stumbling.copy(),
            "persistence": self.controller.persistence.copy(),
        }
        first = self.observer.sample(0.0, force=True)
        first_id = first["sample_id"]
        cached = self.observer.sample(0.005)
        self.assertIs(cached, first)
        self.assertEqual(cached["sample_id"], first_id)
        due = self.observer.sample(0.01)
        self.assertEqual(due["sample_id"], first_id + 1)
        forced = self.observer.sample(0.01, force=True)
        self.assertEqual(forced["sample_id"], first_id + 2)

        self.assertEqual(float(self.sim.mj_data.time), data_before["time"])
        for name in ("qpos", "qvel", "ctrl"):
            np.testing.assert_array_equal(getattr(self.sim.mj_data, name), data_before[name])
        for name in ("phases", "magnitudes", "retraction", "stumbling", "persistence"):
            np.testing.assert_array_equal(getattr(self.controller, name), data_before[name])

    def test_trial_counter_resets_while_sample_counter_remains_monotonic(self) -> None:
        first = self.observer.sample(0.0, force=True)
        previous_trial = first["trial_id"]
        previous_sample = first["sample_id"]
        self.observer.begin_trial()
        second = self.observer.sample(0.0, force=True)
        self.assertEqual(second["trial_id"], previous_trial + 1)
        self.assertEqual(second["sample_id"], previous_sample + 1)


class RuntimeStateIsolationTests(unittest.TestCase):
    def test_get_state_deep_copies_nested_observability(self) -> None:
        runtime = FlyRuntime()
        runtime._state["observability"] = {
            "legs": [{"id": "lf", "joint_angle_rad": 0.25}]
        }
        returned = runtime.get_state()
        returned["observability"]["legs"][0]["joint_angle_rad"] = 999.0
        self.assertEqual(
            runtime.get_state()["observability"]["legs"][0]["joint_angle_rad"],
            0.25,
        )


if __name__ == "__main__":
    unittest.main()
