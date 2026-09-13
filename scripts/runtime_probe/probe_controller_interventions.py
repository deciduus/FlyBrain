"""Headless causal probe of the local FastHybridTurningController.

This is a controller/mechanics intervention, not a learning, connectome, or
agent-reasoning experiment. A fixed world-coordinate force pulse is applied to
the thorax, with or without the controller's leg-correction output. CPG state,
gait, adhesion, and actuator feedback remain enabled in both conditions.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_PATH = PROJECT_ROOT / "outputs" / "probe" / "controller_interventions.json"
CACHE_DIR = PROJECT_ROOT / ".runtime" / ".cache"
os.environ.setdefault("FLYGYM_ASSET_CACHE_DIR", str(CACHE_DIR / "flygym_assets"))
os.environ.setdefault("MPLCONFIGDIR", str(CACHE_DIR / "matplotlib"))
os.environ.setdefault("NUMBA_CACHE_DIR", str(CACHE_DIR / "numba"))
sys.path.insert(0, str(PROJECT_ROOT))

import mujoco  # noqa: E402
from flybrain.controller import FastHybridTurningController, FastObservationReader  # noqa: E402
from flygym import Simulation  # noqa: E402
from flygym.anatomy import BodySegment, ContactBodiesPreset  # noqa: E402
from flygym.compose import FlatGroundWorld  # noqa: E402
from flygym.compose.fly import ActuatorType  # noqa: E402
from flygym.utils.math import Rotation3D  # noqa: E402
from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly  # noqa: E402


DT = 1e-4
DURATION_S = 1.5
PULSE_START_S = 0.5
PULSE_DURATION_S = 0.02
SAMPLE_EVERY_STEPS = 100
SEEDS = (0, 1, 2)
SIGNAL = np.array([1.0, 1.0], dtype=float)
INVERTED_TILT_DEG = 90.0
OUTPUT_TOL = 1e-12


def make_simulation() -> tuple:
    fly = make_locomotion_fly(name="probe", add_adhesion=True, colorize=False)
    world = FlatGroundWorld()
    world.add_fly(
        fly,
        [0, 0, 0.8],
        Rotation3D("quat", [1, 0, 0, 0]),
        bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY,
        add_ground_contact_sensors=False,
    )
    sim = Simulation(world)
    preprogrammed = PreprogrammedSteps()
    body_order = fly.get_bodysegs_order()
    raw_fly_body_ids = np.asarray(
        sim._internal_bodyids_by_fly[fly.name], dtype=int
    )
    # FlyGym's body-order mapping contains -1 for the articulated fly root,
    # which has no corresponding MuJoCo body. Exclude that sentinel explicitly.
    fly_body_ids = np.unique(
        raw_fly_body_ids[
            (raw_fly_body_ids >= 0) & (raw_fly_body_ids < sim.mj_model.nbody)
        ]
    )
    thorax_idx = body_order.index(BodySegment("c_thorax"))
    # thorax_idx indexes FlyGym's original body order, not the sorted mass-ID set.
    thorax_body_id = int(raw_fly_body_ids[thorax_idx])
    position_actuator_ids = np.asarray(
        sim._intern_actuatorids_by_type_by_fly[ActuatorType.POSITION][fly.name],
        dtype=int,
    )
    return (
        fly,
        sim,
        preprogrammed,
        thorax_idx,
        thorax_body_id,
        position_actuator_ids,
        fly_body_ids,
    )


def body_state(sim, thorax_body_id: int) -> tuple[np.ndarray, np.ndarray, float]:
    position = sim.mj_data.xpos[thorax_body_id].copy()
    rotation = sim.mj_data.xmat[thorax_body_id].reshape(3, 3)
    up = rotation[:, 2].copy()
    tilt = np.degrees(np.arccos(np.clip(np.dot(up, [0.0, 0.0, 1.0]), -1.0, 1.0)))
    return position, up, float(tilt)


def reset_trial(sim, preprogrammed, main_controller, full_shadow, zero_shadow, reader, seed: int) -> None:
    sim.reset()
    main_controller.reset(seed=seed)
    full_shadow.reset(seed=seed)
    zero_shadow.reset(seed=seed)
    reader.apply(preprogrammed.default_pose, np.ones(6, dtype=bool))
    sim.warmup()


def run_trial(controller_condition: str, environment_condition: str, seed: int) -> dict:
    ablated = controller_condition == "reflex_output_ablated"
    (
        fly,
        sim,
        preprogrammed,
        thorax_idx,
        thorax_body_id,
        actuator_ids,
        fly_body_ids,
    ) = make_simulation()
    main_controller = FastHybridTurningController(sim.timestep, preprogrammed)
    full_shadow = FastHybridTurningController(sim.timestep, preprogrammed)
    zero_shadow = FastHybridTurningController(sim.timestep, preprogrammed)
    if ablated:
        main_controller.correction_vectors.fill(0.0)
    zero_shadow.correction_vectors.fill(0.0)
    reader = FastObservationReader(sim, fly)
    thorax_body_name = sim.mj_model.body(thorax_body_id).name
    reader_thorax_body_id = int(reader.thorax_id)
    reader_thorax_body_name = sim.mj_model.body(reader_thorax_body_id).name
    thorax_target_valid = (
        thorax_body_id == reader_thorax_body_id
        and thorax_body_name == reader_thorax_body_name
        and thorax_body_name == f"{fly.name}/c_thorax"
    )

    # Compile the actual reader/controller input layout before timing. The
    # synthetic warm_compile helper uses dummy arrays; this call uses the real
    # MuJoCo observation shapes and is followed by a full reset.
    reset_trial(sim, preprogrammed, main_controller, full_shadow, zero_shadow, reader, seed)
    warm_observation = reader.read()
    main_controller.step(SIGNAL, *warm_observation)
    full_shadow.step(SIGNAL, *warm_observation)
    zero_shadow.step(SIGNAL, *warm_observation)
    reset_trial(sim, preprogrammed, main_controller, full_shadow, zero_shadow, reader, seed)
    if abs(sim.timestep - DT) > 1e-12 or abs(main_controller.timestep - DT) > 1e-12:
        raise RuntimeError(f"Expected physics/controller dt={DT}, got {sim.timestep}/{main_controller.timestep}")

    time_origin = float(sim.mj_data.time)
    start_position, start_up, start_tilt = body_state(sim, thorax_body_id)
    fly_mass_sum = float(np.sum(sim.mj_model.body_mass[fly_body_ids]))
    total_model_mass = float(np.sum(sim.mj_model.body_mass))
    nonfly_mass_sum = total_model_mass - fly_mass_sum
    gravity = np.asarray(sim.mj_model.opt.gravity, dtype=float).copy()
    gravity_norm = float(np.linalg.norm(gravity))
    force_magnitude = 2.0 * fly_mass_sum * gravity_norm
    planned_push_force = np.array([0.0, force_magnitude, 0.0], dtype=float)
    applied_force = planned_push_force if environment_condition == "thorax_lateral_y_push" else np.zeros(3, dtype=float)
    n_steps = int(round(DURATION_S / sim.timestep))
    pulse_start_step = int(round(PULSE_START_S / sim.timestep))
    pulse_steps = int(round(PULSE_DURATION_S / sim.timestep))
    pulse_end_step = pulse_start_step + pulse_steps
    trajectory: list[dict] = []
    realized_pulse_steps: list[int] = []
    work_model_units = 0.0
    max_tilt = start_tilt
    inverted_steps = 0
    full_correction_activity_steps = 0
    main_output_activity_steps = 0
    max_full_output_delta = 0.0
    max_main_output_delta = 0.0
    max_main_shadow_mismatch = 0.0
    main_shadow_adhesion_mismatch_steps = 0

    started = time.perf_counter()
    try:
        for step_idx in range(n_steps):
            pulse_active = environment_condition == "thorax_lateral_y_push" and pulse_start_step <= step_idx < pulse_end_step
            sim.mj_data.xfrc_applied[thorax_body_id, :] = 0.0
            if pulse_active:
                # xfrc_applied is a world-coordinate wrench at the body's COM;
                # torque remains explicitly zero.
                sim.mj_data.xfrc_applied[thorax_body_id, :3] = applied_force
                realized_pulse_steps.append(step_idx)

            observation = reader.read()
            main_angles, main_adhesion = main_controller.step(SIGNAL, *observation)
            full_angles, full_adhesion = full_shadow.step(SIGNAL, *observation)
            zero_angles, zero_adhesion = zero_shadow.step(SIGNAL, *observation)
            full_delta_linf = float(np.max(np.abs(np.asarray(full_angles) - np.asarray(zero_angles))))
            main_delta_linf = float(np.max(np.abs(np.asarray(main_angles) - np.asarray(zero_angles))))
            expected_main_angles = zero_angles if ablated else full_angles
            expected_main_adhesion = zero_adhesion if ablated else full_adhesion
            main_shadow_mismatch = float(
                np.max(np.abs(np.asarray(main_angles) - np.asarray(expected_main_angles)))
            )
            main_shadow_adhesion_mismatch_steps += int(
                not np.array_equal(main_adhesion, expected_main_adhesion)
            )
            max_full_output_delta = max(max_full_output_delta, full_delta_linf)
            max_main_output_delta = max(max_main_output_delta, main_delta_linf)
            max_main_shadow_mismatch = max(
                max_main_shadow_mismatch, main_shadow_mismatch
            )
            full_correction_activity_steps += int(full_delta_linf > OUTPUT_TOL)
            main_output_activity_steps += int(main_delta_linf > OUTPUT_TOL)

            reader.apply(main_angles, main_adhesion)
            mujoco.mj_forward(sim.mj_model, sim.mj_data)
            actuator_force = sim.mj_data.actuator_force[actuator_ids].copy()
            actuator_velocity = sim.mj_data.actuator_velocity[actuator_ids].copy()
            work_model_units += float(np.sum(np.abs(actuator_force * actuator_velocity)) * sim.timestep)
            sim.step()
            mujoco.mj_forward(sim.mj_model, sim.mj_data)
            position, up, tilt = body_state(sim, thorax_body_id)
            max_tilt = max(max_tilt, tilt)
            inverted_steps += int(tilt >= INVERTED_TILT_DEG)
            if step_idx % SAMPLE_EVERY_STEPS == 0 or step_idx == n_steps - 1:
                trajectory.append(
                    {
                        "t_s": float(sim.mj_data.time - time_origin),
                        "thorax_position_model_units": position.tolist(),
                        "thorax_up_vector_world": up.tolist(),
                        "thorax_tilt_deg": tilt,
                        "full_correction_target_delta_linf": full_delta_linf,
                        "main_correction_target_delta_linf": main_delta_linf,
                        "main_retraction_state": main_controller.retraction.tolist(),
                        "main_stumbling_state": main_controller.stumbling.tolist(),
                    }
                )
    finally:
        sim.mj_data.xfrc_applied[thorax_body_id, :] = 0.0

    wall_s = time.perf_counter() - started
    mujoco.mj_forward(sim.mj_model, sim.mj_data)
    end_position, end_up, end_tilt = body_state(sim, thorax_body_id)
    expected_pulse_steps = list(range(pulse_start_step, pulse_end_step)) if environment_condition == "thorax_lateral_y_push" else []
    return {
        "controller_condition": controller_condition,
        "environment_condition": environment_condition,
        "seed": seed,
        "duration_s": DURATION_S,
        "steps": n_steps,
        "physics_timestep_s": float(sim.timestep),
        "controller_timestep_s": float(main_controller.timestep),
        "wall_s": wall_s,
        "step_throughput_hz": n_steps / wall_s,
        "sim_realtime_factor": DURATION_S / wall_s,
        "start_position_model_units": start_position.tolist(),
        "end_position_model_units": end_position.tolist(),
        "displacement_model_units": (end_position - start_position).tolist(),
        "planar_displacement_model_units": float(np.linalg.norm((end_position - start_position)[:2])),
        "max_body_tilt_deg": max_tilt,
        "inverted_threshold_deg": INVERTED_TILT_DEG,
        "inverted_duration_s": inverted_steps * sim.timestep,
        "position_actuator_mechanical_absolute_work_model_units": work_model_units,
        "work_scope": "sum(abs(actuator_force * actuator_velocity)) * dt over position actuators only; model units, not metabolic energy",
        "external_force_work": "unmeasured",
        "full_correction_activity_steps": full_correction_activity_steps,
        "main_correction_output_activity_steps": main_output_activity_steps,
        "max_full_correction_target_delta_linf": max_full_output_delta,
        "max_main_correction_target_delta_linf": max_main_output_delta,
        "max_main_matched_shadow_target_mismatch_linf": max_main_shadow_mismatch,
        "main_matched_shadow_adhesion_mismatch_steps": main_shadow_adhesion_mismatch_steps,
        "main_ablation_valid": (not ablated or max_main_output_delta <= OUTPUT_TOL),
        "planned_push_force_model_units": planned_push_force.tolist(),
        "applied_force_model_units": applied_force.tolist(),
        "applied_force_magnitude_model_units": float(np.linalg.norm(applied_force)),
        "pulse_impulse_model_units": (applied_force * len(realized_pulse_steps) * sim.timestep).tolist(),
        "pulse_start_requested_s": PULSE_START_S,
        "pulse_duration_requested_s": PULSE_DURATION_S,
        "pulse_start_step": pulse_start_step,
        "pulse_end_step_exclusive": pulse_end_step,
        "realized_pulse_steps": realized_pulse_steps,
        "realized_pulse_steps_valid": realized_pulse_steps == expected_pulse_steps,
        "force_target": {
            "body_id_from_original_flygym_mapping": thorax_body_id,
            "body_name_from_original_flygym_mapping": thorax_body_name,
            "fast_observation_reader_thorax_id": reader_thorax_body_id,
            "fast_observation_reader_thorax_name": reader_thorax_body_name,
            "expected_body_name": f"{fly.name}/c_thorax",
            "mapping_valid": thorax_target_valid,
        },
        "fly_body_mass_sum_model_units": fly_mass_sum,
        "nonfly_body_mass_sum_model_units": nonfly_mass_sum,
        "total_model_mass_sum_model_units": total_model_mass,
        "selected_fly_body_count": int(fly_body_ids.size),
        "model_body_count": int(sim.mj_model.nbody),
        "force_mass_scope": "sum of body_mass for unique valid nonnegative IDs from sim._internal_bodyids_by_fly[fly.name]; the FlyGym -1 root sentinel is excluded",
        "gravity_model_units": gravity.tolist(),
        "gravity_norm_model_units": gravity_norm,
        "start_up_vector_world": start_up.tolist(),
        "end_up_vector_world": end_up.tolist(),
        "start_tilt_deg": start_tilt,
        "end_tilt_deg": end_tilt,
        "trajectory_sample_hz_nominal": 1.0 / (SAMPLE_EVERY_STEPS * sim.timestep),
        "trajectory": trajectory,
    }


def finite_check(value) -> bool:
    if isinstance(value, dict):
        return all(finite_check(item) for item in value.values())
    if isinstance(value, list):
        return all(finite_check(item) for item in value)
    if isinstance(value, (float, int)):
        return bool(np.isfinite(value))
    return True


def scalar_deltas(first: dict, second: dict) -> dict:
    keys = ("planar_displacement_model_units", "max_body_tilt_deg", "inverted_duration_s", "position_actuator_mechanical_absolute_work_model_units")
    return {key: abs(float(first[key]) - float(second[key])) for key in keys}


def trajectory_matrix(trial: dict) -> np.ndarray:
    rows = []
    for sample in trial["trajectory"]:
        rows.append(
            [
                sample["t_s"],
                *sample["thorax_position_model_units"],
                *sample["thorax_up_vector_world"],
                sample["thorax_tilt_deg"],
                sample["full_correction_target_delta_linf"],
                sample["main_correction_target_delta_linf"],
                *sample["main_retraction_state"],
                *sample["main_stumbling_state"],
            ]
        )
    return np.asarray(rows, dtype=float)


def paired_prefix_checks(trials: list[dict]) -> dict:
    by_key = {
        (
            trial["controller_condition"],
            trial["environment_condition"],
            trial["seed"],
        ): trial
        for trial in trials
    }
    checks = {}
    for controller in ("full", "reflex_output_ablated"):
        checks[controller] = {}
        for seed in SEEDS:
            sham = by_key[(controller, "sham", seed)]
            push = by_key[(controller, "thorax_lateral_y_push", seed)]
            sham_prefix = np.asarray(
                [
                    [
                        *sample["thorax_position_model_units"],
                        *sample["thorax_up_vector_world"],
                        sample["full_correction_target_delta_linf"],
                        sample["main_correction_target_delta_linf"],
                    ]
                    for sample in sham["trajectory"]
                    if sample["t_s"] < PULSE_START_S
                ],
                dtype=float,
            )
            push_prefix = np.asarray(
                [
                    [
                        *sample["thorax_position_model_units"],
                        *sample["thorax_up_vector_world"],
                        sample["full_correction_target_delta_linf"],
                        sample["main_correction_target_delta_linf"],
                    ]
                    for sample in push["trajectory"]
                    if sample["t_s"] < PULSE_START_S
                ],
                dtype=float,
            )
            if sham_prefix.shape != push_prefix.shape or sham_prefix.size == 0:
                max_delta = float("inf")
            else:
                max_delta = float(np.max(np.abs(sham_prefix - push_prefix)))
            checks[controller][str(seed)] = {
                "samples": int(sham_prefix.shape[0]),
                "position_up_and_target_delta_max_abs_delta": max_delta,
            }
    return checks


def correction_activity_by_condition(trials: list[dict]) -> dict:
    return {
        f"{trial['controller_condition']}|{trial['environment_condition']}|seed{trial['seed']}": {
            "full_shadow_activity_steps": trial["full_correction_activity_steps"],
            "main_activity_steps": trial["main_correction_output_activity_steps"],
            "max_full_target_delta_linf": trial[
                "max_full_correction_target_delta_linf"
            ],
            "max_main_target_delta_linf": trial[
                "max_main_correction_target_delta_linf"
            ],
        }
        for trial in trials
    }


def paired_effects(trials: list[dict]) -> dict:
    by_key = {(trial["controller_condition"], trial["environment_condition"], trial["seed"]): trial for trial in trials}
    metrics = ("planar_displacement_model_units", "max_body_tilt_deg", "inverted_duration_s", "position_actuator_mechanical_absolute_work_model_units")
    within_seed = {}
    did = {}
    for seed in SEEDS:
        within_seed[str(seed)] = {}
        for controller in ("full", "reflex_output_ablated"):
            push = by_key[(controller, "thorax_lateral_y_push", seed)]
            sham = by_key[(controller, "sham", seed)]
            within_seed[str(seed)][controller] = {metric: float(push[metric] - sham[metric]) for metric in metrics}
        did[str(seed)] = {metric: float(within_seed[str(seed)]["full"][metric] - within_seed[str(seed)]["reflex_output_ablated"][metric]) for metric in metrics}
    return {"within_seed_push_minus_sham": within_seed, "difference_in_differences": did}


def main() -> None:
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    trials = []
    for controller_condition in ("full", "reflex_output_ablated"):
        for environment_condition in ("sham", "thorax_lateral_y_push"):
            for seed in SEEDS:
                trials.append(run_trial(controller_condition, environment_condition, seed))
    repeated = run_trial("full", "sham", 0)
    trials.append(repeated)
    repeated_reference = next(trial for trial in trials[:-1] if trial["controller_condition"] == "full" and trial["environment_condition"] == "sham" and trial["seed"] == 0)
    reference_traj = trajectory_matrix(repeated_reference)
    repeated_traj = trajectory_matrix(repeated)
    starts = np.asarray([trial["start_position_model_units"] for trial in trials])
    start_up_vectors = np.asarray([trial["start_up_vector_world"] for trial in trials])
    start_tilts = np.asarray([trial["start_tilt_deg"] for trial in trials])
    repeat_scalar_abs_delta = scalar_deltas(repeated_reference, repeated)
    repeat_trajectory_max_abs_delta = float(
        np.max(np.abs(reference_traj - repeated_traj))
    )
    prefix_checks = paired_prefix_checks(trials[:-1])
    prefix_valid = all(
        check["position_up_and_target_delta_max_abs_delta"] <= OUTPUT_TOL
        for controller_checks in prefix_checks.values()
        for check in controller_checks.values()
    )
    validation = {
        "all_trials_finite": all(finite_check(trial) for trial in trials),
        "reset_start_positions_match": bool(
            np.allclose(starts, starts[0], atol=OUTPUT_TOL, rtol=0)
        ),
        "reset_start_up_vectors_match": bool(
            np.allclose(
                start_up_vectors, start_up_vectors[0], atol=OUTPUT_TOL, rtol=0
            )
        ),
        "reset_start_tilts_match": bool(
            np.allclose(start_tilts, start_tilts[0], atol=OUTPUT_TOL, rtol=0)
        ),
        "all_dt_match": all(
            abs(trial["physics_timestep_s"] - DT) <= OUTPUT_TOL
            and abs(trial["controller_timestep_s"] - DT) <= OUTPUT_TOL
            for trial in trials
        ),
        "all_pulse_step_realization_valid": all(
            trial["realized_pulse_steps_valid"] for trial in trials
        ),
        "sham_realized_impulse_zero": all(
            np.max(np.abs(trial["pulse_impulse_model_units"])) <= OUTPUT_TOL
            for trial in trials
            if trial["environment_condition"] == "sham"
        ),
        "push_applied_force_matches_planned": all(
            np.allclose(
                trial["applied_force_model_units"],
                trial["planned_push_force_model_units"],
                atol=OUTPUT_TOL,
                rtol=0,
            )
            for trial in trials
            if trial["environment_condition"] == "thorax_lateral_y_push"
        ),
        "all_force_targets_are_reader_verified_thorax": all(
            trial["force_target"]["mapping_valid"] for trial in trials
        ),
        "fly_body_mass_positive": all(
            trial["fly_body_mass_sum_model_units"] > 0 for trial in trials
        ),
        "fly_mass_selection_consistent": all(
            trial["nonfly_body_mass_sum_model_units"] >= -OUTPUT_TOL
            and trial["fly_body_mass_sum_model_units"]
            <= trial["total_model_mass_sum_model_units"] + OUTPUT_TOL
            and abs(
                trial["fly_body_mass_sum_model_units"]
                + trial["nonfly_body_mass_sum_model_units"]
                - trial["total_model_mass_sum_model_units"]
            )
            <= OUTPUT_TOL
            and 0 < trial["selected_fly_body_count"] <= trial["model_body_count"]
            for trial in trials
        ),
        "all_ablation_outputs_zero": all(
            trial["main_ablation_valid"]
            for trial in trials
            if trial["controller_condition"] == "reflex_output_ablated"
        ),
        "all_main_controllers_match_expected_shadow": all(
            trial["max_main_matched_shadow_target_mismatch_linf"] <= OUTPUT_TOL
            and trial["main_matched_shadow_adhesion_mismatch_steps"] == 0
            for trial in trials
        ),
        "paired_sham_push_pre_pulse_prefixes_match": prefix_valid,
        "repeat_scalar_metrics_match": max(repeat_scalar_abs_delta.values())
        <= OUTPUT_TOL,
        "repeat_trajectory_matches": repeat_trajectory_max_abs_delta
        <= OUTPUT_TOL,
        "repeat_full_sham_seed0_scalar_abs_delta": repeat_scalar_abs_delta,
        "repeat_full_sham_seed0_trajectory_max_abs_delta": repeat_trajectory_max_abs_delta,
    }
    report = {
        "schema": "controller_intervention_probe.v3",
        "purpose": "Causal force-pulse probe of the local procedural FastHybridTurningController; no learning, connectome, or agent-reasoning claim.",
        "python": os.sys.version.split()[0],
        "flygym": "2.1.0",
        "mujoco": mujoco.__version__,
        "backend": "FlyGym Simulation (MuJoCo CPU stepping)",
        "physics_units": "FlyGym positions are documented as mm; force, impulse, and actuator work remain unconverted model units. No SI or metabolic interpretation is made.",
        "dt_s": DT,
        "duration_s": DURATION_S,
        "pulse": {"environment_sham": "xfrc_applied thorax wrench held at zero; realized impulse is zero", "environment_push": "fixed world-coordinate +Y force at thorax body center of mass, with zero world torque", "magnitude": "2 * sum(body_mass for selected fly body IDs) * norm(model.opt.gravity)", "start_s": PULSE_START_S, "duration_s": PULSE_DURATION_S},
        "controller_intervention": "reflex_output_ablated trials use an instance-local correction_vectors.fill(0), preserving CPG, gait, adhesion, observation reader, and actuator feedback. Matched full and zero shadow controllers record actual corrective joint-target differences without changing MuJoCo state.",
        "inversion_definition": "inverted means thorax local-z versus world-z tilt >= 90 degrees; duration is counted at physics dt. No recovery claim is inferred.",
        "provenance": {"scaffold": "scripts/runtime_probe/smoke_flygym.py", "controller": "flybrain.controller.FastHybridTurningController and FastObservationReader", "upstream_basis": "FlyGym 2.1 packaged procedural CPG/hybrid controller and stepping trajectories", "controller_warmup": "each controller is compiled once with SIGNAL and FastObservationReader.read() arrays from the real MuJoCo layout, then simulator and controllers are reset before measurement", "force_target_verification": "thorax ID is taken from FlyGym's original body-order mapping and must match FastObservationReader.thorax_id and the named probe/c_thorax MuJoCo body", "work_sampling": "position actuator force and transmission velocity are refreshed by mj_forward after control application and sampled consistently before each sim.step integration", "asset_notice": "No connectome or learning is used; trajectory data provenance remains the installed FlyGym package provenance."},
        "validation_tolerance": OUTPUT_TOL,
        "validation": validation,
        "paired_pre_pulse_prefix_checks": prefix_checks,
        "correction_activity_manipulation_check": correction_activity_by_condition(
            trials[:-1]
        ),
        "paired_effects": paired_effects(trials[:-1]),
        "trials": trials,
    }
    required_checks = {
        key: value
        for key, value in validation.items()
        if isinstance(value, bool)
    }
    failed_checks = [key for key, passed in required_checks.items() if not passed]
    if failed_checks:
        raise RuntimeError(
            "Controller intervention probe technical validation failed: "
            + ", ".join(failed_checks)
        )
    OUTPUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT_PATH), "validation": report["validation"], "correction_activity_manipulation_check": report["correction_activity_manipulation_check"], "paired_effects": report["paired_effects"]}, indent=2))


if __name__ == "__main__":
    main()
