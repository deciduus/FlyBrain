"""Low-overhead implementation of FlyGym's v2 hybrid turning controller.

The equations and constants follow the Apache-2.0 FlyGym 2.1 implementation in
``flygym_demo.complex_terrain``. This module keeps the same 10 kHz controller
semantics while caching model lookups and compiling the small numerical kernel.
"""

from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault(
    "NUMBA_CACHE_DIR", str(PROJECT_ROOT / ".runtime" / ".cache" / "numba")
)

import mujoco
from numba import njit
import numpy as np

from flygym.compose import ActuatorType
from flygym_demo.complex_terrain import (
    HybridTurningController,
    PreprogrammedSteps,
)
from flygym_demo.complex_terrain.common import (
    dof_spec_to_jointdof,
    get_default_locomotion_dof_order,
)


LEGS = ("lf", "lm", "lh", "rf", "rm", "rh")
STUMBLING_LINKS = ("tibia", "tarsus1", "tarsus2")


@njit(cache=True)
def _spline_value(x, coeffs, phase, output):
    """Evaluate SciPy's periodic CubicSpline coefficient layout in place."""
    period = x[-1] - x[0]
    wrapped = (phase - x[0]) % period + x[0]
    interval = np.searchsorted(x, wrapped, side="right") - 1
    if interval >= x.size - 1:
        interval = x.size - 2
    dx = wrapped - x[interval]
    for dof in range(7):
        output[dof] = (
            ((coeffs[0, interval, dof] * dx + coeffs[1, interval, dof]) * dx
             + coeffs[2, interval, dof])
            * dx
            + coeffs[3, interval, dof]
        )


@njit(cache=True)
def _interp_phase_gain(phase, swing_end, swing_extension):
    points = np.empty(5, dtype=np.float64)
    points[0] = 0.0
    points[1] = swing_end / 2.0
    points[2] = swing_end + swing_extension
    points[3] = (swing_end + 2.0 * np.pi) / 2.0
    points[4] = 2.0 * np.pi
    values = (0.0, 0.8, 0.0, -0.1, 0.0)
    if phase <= points[0]:
        return values[0]
    for idx in range(4):
        if phase <= points[idx + 1]:
            fraction = (phase - points[idx]) / (points[idx + 1] - points[idx])
            return values[idx] + fraction * (values[idx + 1] - values[idx])
    return values[4]


@njit(cache=True)
def _controller_step(
    timestep,
    descending_signal,
    thorax_z,
    tarsus5_z,
    contact_forces,
    heading,
    phases,
    magnitudes,
    base_freqs,
    coupling_weights,
    phase_biases,
    convergence_coefs,
    retraction,
    stumbling,
    persistence,
    spline_x,
    spline_coeffs,
    neutral_pose,
    swing_ends,
    correction_vectors,
    output_map,
    joint_output,
    adhesion_output,
):
    intrinsic_freqs = base_freqs.copy()
    intrinsic_amps = np.empty(6, dtype=np.float64)
    left_amp = abs(descending_signal[0])
    right_amp = abs(descending_signal[1])
    for idx in range(3):
        intrinsic_amps[idx] = left_amp
        intrinsic_amps[idx + 3] = right_amp
        if descending_signal[0] < 0:
            intrinsic_freqs[idx] *= -1.0
        if descending_signal[1] < 0:
            intrinsic_freqs[idx + 3] *= -1.0

    end_effector_z = thorax_z - tarsus5_z
    sorted_idx = np.argsort(end_effector_z)
    retract_leg = -1
    if end_effector_z[sorted_idx[-1]] > end_effector_z[sorted_idx[-3]] + 0.05:
        retract_leg = sorted_idx[-1]
        if retraction[retract_leg] > 20.0:
            persistence[retract_leg] = 1

    for leg in range(6):
        if persistence[leg] > 0:
            persistence[leg] += 1
            if persistence[leg] > 20:
                persistence[leg] = 0

    stumbling_mask = np.zeros(6, dtype=np.bool_)
    for leg in range(6):
        for link in range(3):
            projected = 0.0
            for axis in range(3):
                projected += contact_forces[leg, link, axis] * heading[axis]
            if projected < -1.0:
                stumbling_mask[leg] = True
                break

    next_phases = np.empty(6, dtype=np.float64)
    next_magnitudes = np.empty(6, dtype=np.float64)
    for row in range(6):
        coupling = 0.0
        for col in range(6):
            coupling += (
                magnitudes[col]
                * coupling_weights[row, col]
                * np.sin(phases[col] - phases[row] - phase_biases[row, col])
            )
        next_phases[row] = phases[row] + (
            2.0 * np.pi * intrinsic_freqs[row] + coupling
        ) * timestep
        next_magnitudes[row] = magnitudes[row] + (
            convergence_coefs[row] * (intrinsic_amps[row] - magnitudes[row])
        ) * timestep
    phases[:] = next_phases
    magnitudes[:] = next_magnitudes

    angles_by_source = np.empty(42, dtype=np.float64)
    spline_angles = np.empty(7, dtype=np.float64)
    for leg in range(6):
        if leg == retract_leg or persistence[leg] > 0:
            retraction[leg] += 800.0 * timestep
        else:
            retraction[leg] = max(0.0, retraction[leg] - 700.0 * timestep)

        if stumbling_mask[leg]:
            stumbling[leg] += 2200.0 * timestep
        else:
            stumbling[leg] = max(0.0, stumbling[leg] - 1800.0 * timestep)

        if retraction[leg] > 0.0:
            net_correction = retraction[leg]
            stumbling[leg] = 0.0
        else:
            net_correction = stumbling[leg]
        net_correction = min(max(net_correction, 0.0), 80.0)

        phase = phases[leg]
        phase_wrapped = phase % (2.0 * np.pi)
        _spline_value(spline_x, spline_coeffs[leg], phase, spline_angles)
        phase_gain = _interp_phase_gain(phase_wrapped, swing_ends[leg], np.pi / 4.0)
        for dof in range(7):
            base_angle = neutral_pose[leg, dof]
            angle = base_angle + magnitudes[leg] * (spline_angles[dof] - base_angle)
            angle += net_correction * phase_gain * correction_vectors[leg, dof]
            angles_by_source[leg * 7 + dof] = angle
        adhesion_output[leg] = not (
            0.0 < phase_wrapped < swing_ends[leg] + np.pi / 4.0
        )

    for output_idx in range(42):
        joint_output[output_idx] = angles_by_source[output_map[output_idx]]


class FastHybridTurningController:
    """Numerically matched controller with persistent arrays and a fused kernel."""

    def __init__(self, timestep: float, preprogrammed_steps: PreprogrammedSteps):
        reference = HybridTurningController(
            timestep=timestep, preprogrammed_steps=preprogrammed_steps
        )
        cpg = reference.cpg_network
        self.timestep = float(timestep)
        self.base_freqs = cpg.intrinsic_freqs.copy()
        self.coupling_weights = cpg.coupling_weights.copy()
        self.phase_biases = cpg.phase_biases.copy()
        self.convergence_coefs = cpg.convergence_coefs.copy()
        self.phases = np.empty(6, dtype=np.float64)
        self.magnitudes = np.empty(6, dtype=np.float64)
        self.retraction = np.zeros(6, dtype=np.float64)
        self.stumbling = np.zeros(6, dtype=np.float64)
        self.persistence = np.zeros(6, dtype=np.int64)
        self.spline_x = preprogrammed_steps._psi_funcs[LEGS[0]].x.copy()
        self.spline_coeffs = np.stack(
            [preprogrammed_steps._psi_funcs[leg].c for leg in LEGS]
        )
        self.neutral_pose = np.stack(
            [preprogrammed_steps.neutral_pos[leg][:, 0] for leg in LEGS]
        )
        self.swing_ends = np.array(
            [preprogrammed_steps.swing_period[leg][1] for leg in LEGS]
        )
        correction_by_position = {
            "f": np.array([-0.03, 0.0, 0.0, -0.03, 0.0, 0.03, 0.03]),
            "m": np.array([-0.015, 0.001, 0.025, -0.02, 0.0, -0.02, 0.0]),
            "h": np.array([0.0, 0.0, 0.0, -0.02, 0.0, 0.01, -0.02]),
        }
        right_sign = np.array([1.0, -1.0, -1.0, 1.0, -1.0, 1.0, 1.0])
        self.correction_vectors = np.stack(
            [
                correction_by_position[leg[1]]
                * (right_sign if leg.startswith("r") else 1.0)
                for leg in LEGS
            ]
        )
        source_dofs = [
            dof_spec_to_jointdof(leg, dof_spec)
            for leg in LEGS
            for dof_spec in preprogrammed_steps.dofs_per_leg
        ]
        self.output_map = np.array(
            [source_dofs.index(dof) for dof in get_default_locomotion_dof_order()],
            dtype=np.int64,
        )
        self.joint_output = np.empty(42, dtype=np.float64)
        self.adhesion_output = np.empty(6, dtype=np.bool_)
        self.reset(seed=0)

    def warm_compile(self) -> None:
        self.step(
            np.zeros(2),
            1.0,
            np.zeros(6),
            np.zeros((6, 3, 3)),
            np.array([1.0, 0.0, 0.0]),
        )
        self.reset(seed=0)

    def reset(self, *, seed: int = 0) -> None:
        random_state = np.random.RandomState(seed)
        self.phases[:] = random_state.random(6) * 2.0 * np.pi
        self.magnitudes[:] = 0.0
        self.retraction[:] = 0.0
        self.stumbling[:] = 0.0
        self.persistence[:] = 0

    def step(
        self,
        descending_signal: np.ndarray,
        thorax_z: float,
        tarsus5_z: np.ndarray,
        contact_forces: np.ndarray,
        heading: np.ndarray,
    ) -> tuple[np.ndarray, np.ndarray]:
        signal = np.asarray(descending_signal, dtype=np.float64)
        if signal.shape != (2,):
            raise ValueError("descending_signal must have shape (2,).")
        _controller_step(
            self.timestep,
            signal,
            thorax_z,
            tarsus5_z,
            contact_forces,
            heading,
            self.phases,
            self.magnitudes,
            self.base_freqs,
            self.coupling_weights,
            self.phase_biases,
            self.convergence_coefs,
            self.retraction,
            self.stumbling,
            self.persistence,
            self.spline_x,
            self.spline_coeffs,
            self.neutral_pose,
            self.swing_ends,
            self.correction_vectors,
            self.output_map,
            self.joint_output,
            self.adhesion_output,
        )
        return self.joint_output, self.adhesion_output


class FastObservationReader:
    """Read the same controller inputs with model IDs resolved once."""

    def __init__(self, sim, fly):
        self.sim = sim
        self.fly = fly
        fly_name = fly.name
        bodyseg_cls = type(fly).BODY_SEGMENT_CLASS
        body_order = fly.get_bodysegs_order()
        body_ids = sim._internal_bodyids_by_fly[fly_name]
        self.thorax_id = int(body_ids[body_order.index(bodyseg_cls("c_thorax"))])
        self.tarsus5_ids = np.array(
            [
                body_ids[body_order.index(bodyseg_cls(f"{leg}_tarsus5"))]
                for leg in LEGS
            ],
            dtype=np.int32,
        )
        geom_by_segment = sim._internal_geomid_by_bodyseg_by_fly[fly_name]
        self.geom_to_force_slot = np.full(sim.mj_model.ngeom, -1, dtype=np.int32)
        for leg_idx, leg in enumerate(LEGS):
            for link_idx, link in enumerate(STUMBLING_LINKS):
                geom_id = geom_by_segment[bodyseg_cls(f"{leg}_{link}")]
                self.geom_to_force_slot[geom_id] = leg_idx * 3 + link_idx
        self.ground_geom = np.zeros(sim.mj_model.ngeom, dtype=np.bool_)
        self.ground_geom[sim._internal_ground_geom_ids] = True
        self.forces = np.zeros((6, 3, 3), dtype=np.float64)
        self.tarsus5_z = np.empty(6, dtype=np.float64)
        self.heading = np.empty(3, dtype=np.float64)
        self.wrench = np.empty(6, dtype=np.float64)
        self.position_actuator_ids = sim._intern_actuatorids_by_type_by_fly[
            ActuatorType.POSITION
        ][fly_name]
        self.adhesion_actuator_ids = sim._intern_adhesionactuatorids_by_fly[fly_name]

    def read(self) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
        data = self.sim.mj_data
        for leg in range(6):
            self.tarsus5_z[leg] = data.xpos[self.tarsus5_ids[leg], 2]
        self.forces.fill(0.0)
        contacts = data.contact
        for contact_id in range(data.ncon):
            if contacts.exclude[contact_id]:
                continue
            geom1 = int(contacts.geom1[contact_id])
            geom2 = int(contacts.geom2[contact_id])
            slot = int(self.geom_to_force_slot[geom1])
            sign = -1.0
            if slot >= 0:
                if not self.ground_geom[geom2]:
                    continue
            else:
                slot = int(self.geom_to_force_slot[geom2])
                sign = 1.0
                if slot < 0 or not self.ground_geom[geom1]:
                    continue
            mujoco.mj_contactForce(
                self.sim.mj_model, data, contact_id, self.wrench
            )
            frame = contacts.frame[contact_id]
            leg_idx, link_idx = divmod(slot, 3)
            for axis in range(3):
                world_force = (
                    frame[axis] * self.wrench[0]
                    + frame[3 + axis] * self.wrench[1]
                    + frame[6 + axis] * self.wrench[2]
                )
                self.forces[leg_idx, link_idx, axis] += sign * world_force
        thorax_rotation = data.xmat[self.thorax_id]
        self.heading[0] = thorax_rotation[0]
        self.heading[1] = thorax_rotation[3]
        self.heading[2] = thorax_rotation[6]
        return (
            float(data.xpos[self.thorax_id, 2]),
            self.tarsus5_z,
            self.forces,
            self.heading,
        )

    def apply(self, joint_angles: np.ndarray, adhesion: np.ndarray) -> None:
        ctrl = self.sim.mj_data.ctrl
        ctrl[self.position_actuator_ids] = joint_angles
        ctrl[self.adhesion_actuator_ids] = adhesion
