"""Read-only, low-rate proprioceptive state from a FlyGym simulation.

The values exposed here are direct simulator and procedural-controller signals.
They are not neural activity or a calibrated biological sensory encoding.
"""

from __future__ import annotations

import math
from typing import Any


LEG_IDS = ("lf", "lm", "lh", "rf", "rm", "rh")
LEG_LABELS = (
    "Left front",
    "Left middle",
    "Left hind",
    "Right front",
    "Right middle",
    "Right hind",
)


class SimulatorStateObserver:
    """Cache exact body and leg signals without mutating simulator state."""

    def __init__(
        self,
        sim: Any,
        fly: Any,
        reader: Any,
        controller: Any,
        *,
        max_sample_hz: float = 100.0,
    ) -> None:
        if not math.isfinite(max_sample_hz) or max_sample_hz <= 0:
            raise ValueError("max_sample_hz must be a positive finite number.")

        # Heavy runtime dependencies stay out of module import so planning and
        # bench discovery do not require a configured MuJoCo/FlyGym runtime.
        import mujoco
        import numpy as np
        from flygym_demo.complex_terrain.common import (
            get_default_locomotion_dof_order,
        )

        self._np = np
        self._sim = sim
        self._controller = controller
        self._reader = reader
        self._sample_interval_s = 1.0 / float(max_sample_hz)
        self._last_sample_sim_time_s: float | None = None
        self._sample_id = 0
        self._trial_id = 0
        self._snapshot: dict[str, Any] | None = None

        model = sim.mj_model
        fly_name = fly.name
        self._thorax_body_id = int(reader.thorax_id)
        expected_thorax_name = f"{fly_name}/c_thorax"
        actual_thorax_name = mujoco.mj_id2name(
            model, mujoco.mjtObj.mjOBJ_BODY, self._thorax_body_id
        )
        if actual_thorax_name != expected_thorax_name:
            raise RuntimeError(
                f"Thorax mapping mismatch: expected {expected_thorax_name!r}, "
                f"got {actual_thorax_name!r}."
            )

        dof_order = get_default_locomotion_dof_order()
        target_indices: list[int] = []
        joint_ids: list[int] = []
        qpos_addresses: list[int] = []
        qvel_addresses: list[int] = []
        position_actuator_ids = np.asarray(reader.position_actuator_ids, dtype=np.int32)
        adhesion_actuator_ids = np.asarray(reader.adhesion_actuator_ids, dtype=np.int32)
        if position_actuator_ids.shape != (len(dof_order),):
            raise RuntimeError("Position actuator order does not match FlyGym locomotion DOFs.")
        if adhesion_actuator_ids.shape != (6,):
            raise RuntimeError("Expected exactly six FlyGym adhesion actuators.")

        for leg in LEG_IDS:
            target_index = next(
                (
                    index
                    for index, dof in enumerate(dof_order)
                    if dof.parent.name == f"{leg}_trochanterfemur"
                    and dof.child.name == f"{leg}_tibia"
                    and dof.axis.value == "pitch"
                ),
                None,
            )
            if target_index is None:
                raise RuntimeError(f"No femur-tibia pitch DOF found for leg {leg!r}.")
            joint_name = f"{fly_name}/{leg}_trochanterfemur-{leg}_tibia-pitch"
            joint_id = int(
                mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, joint_name)
            )
            if joint_id < 0:
                raise RuntimeError(f"MuJoCo joint {joint_name!r} was not found.")
            if int(model.jnt_type[joint_id]) != int(mujoco.mjtJoint.mjJNT_HINGE):
                raise RuntimeError(f"Expected {joint_name!r} to be a hinge joint.")
            actuator_id = int(position_actuator_ids[target_index])
            if int(model.actuator_trnid[actuator_id, 0]) != joint_id:
                raise RuntimeError(
                    f"Position target for {joint_name!r} does not drive that joint."
                )
            adhesion_name = mujoco.mj_id2name(
                model,
                mujoco.mjtObj.mjOBJ_ACTUATOR,
                int(adhesion_actuator_ids[len(target_indices)]),
            )
            if adhesion_name != f"{fly_name}/{leg}_tarsus5-adhesion":
                raise RuntimeError(f"Adhesion actuator order mismatch for leg {leg!r}.")

            target_indices.append(target_index)
            joint_ids.append(joint_id)
            qpos_addresses.append(int(model.jnt_qposadr[joint_id]))
            qvel_addresses.append(int(model.jnt_dofadr[joint_id]))

        self._target_indices = np.asarray(target_indices, dtype=np.int32)
        self._position_actuator_ids = position_actuator_ids[self._target_indices]
        self._adhesion_actuator_ids = adhesion_actuator_ids.copy()
        self._joint_ids = np.asarray(joint_ids, dtype=np.int32)
        self._qpos_addresses = np.asarray(qpos_addresses, dtype=np.int32)
        self._qvel_addresses = np.asarray(qvel_addresses, dtype=np.int32)

    @property
    def trial_id(self) -> int:
        return self._trial_id

    @property
    def sample_id(self) -> int:
        return self._sample_id

    def begin_trial(self) -> None:
        """Start a new trial while preserving the runtime-wide sample counter."""
        self._trial_id += 1
        self._last_sample_sim_time_s = None
        self._snapshot = None

    def sample(self, sim_time_s: float, *, force: bool = False) -> dict[str, Any]:
        """Return the cached sample, refreshing at up to 100 Hz unless forced."""
        sim_time_s = float(sim_time_s)
        if not math.isfinite(sim_time_s) or sim_time_s < 0:
            raise ValueError("sim_time_s must be finite and nonnegative.")
        if (
            not force
            and self._snapshot is not None
            and self._last_sample_sim_time_s is not None
            and sim_time_s - self._last_sample_sim_time_s
            < self._sample_interval_s - 1e-12
        ):
            return self._snapshot

        data = self._sim.mj_data
        np = self._np
        rotation = data.xmat[self._thorax_body_id].reshape(3, 3)
        up = rotation[:, 2]
        body_tilt_deg = float(
            np.degrees(np.arccos(np.clip(float(up[2]), -1.0, 1.0)))
        )
        body_height_mm = float(data.xpos[self._thorax_body_id, 2])
        joint_angles = data.qpos[self._qpos_addresses]
        joint_velocities = data.qvel[self._qvel_addresses]
        targets = data.ctrl[self._position_actuator_ids]
        adhesion_commands = data.ctrl[self._adhesion_actuator_ids]
        retraction = self._controller.retraction
        stumbling = self._controller.stumbling

        numeric_arrays = (
            joint_angles,
            joint_velocities,
            targets,
            adhesion_commands,
            retraction,
            stumbling,
        )
        if not math.isfinite(body_tilt_deg) or not math.isfinite(body_height_mm):
            raise RuntimeError("Non-finite thorax observation.")
        if not all(bool(np.all(np.isfinite(values))) for values in numeric_arrays):
            raise RuntimeError("Non-finite leg observation.")
        if not bool(np.all((adhesion_commands == 0.0) | (adhesion_commands == 1.0))):
            raise RuntimeError("Adhesion commands must be binary.")

        self._sample_id += 1
        self._last_sample_sim_time_s = sim_time_s
        self._snapshot = {
            "trial_id": self._trial_id,
            "sample_id": self._sample_id,
            "sim_time_s": sim_time_s,
            "body_tilt_deg": body_tilt_deg,
            "body_height_mm": body_height_mm,
            "legs": [
                {
                    "id": leg,
                    "label": label,
                    "joint_angle_rad": float(joint_angles[index]),
                    "joint_velocity_rad_s": float(joint_velocities[index]),
                    "target_angle_rad": float(targets[index]),
                    "grip_command": bool(adhesion_commands[index]),
                    "retraction_correction": float(retraction[index]),
                    "stumbling_correction": float(stumbling[index]),
                }
                for index, (leg, label) in enumerate(zip(LEG_IDS, LEG_LABELS))
            ],
            "source": "simulator_state",
            "learning_active": False,
        }
        return self._snapshot
