"""Fixed-controller thorax-pulse experiment with strict causal checks.

The experiment measures a procedural FlyGym controller and its mechanics. It
does not implement learning, a connectome, active inference, or agent reasoning.
Heavy simulation dependencies are imported only when ``run`` is called.
"""

from __future__ import annotations

import math
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from typing import Any

from flybrain.bench.contracts import TrialRecorder


EXPERIMENT_ID = "controller_interventions"
EXPERIMENT_VERSION = "1"
DT = 1e-4
OUTPUT_TOL = 1e-12
INVERTED_TILT_DEG = 90.0
CONTROLLER_CONDITIONS = ("full", "reflex_output_ablated")
ENVIRONMENT_CONDITIONS = ("sham", "thorax_lateral_y_push")
DEFAULT_PARAMETERS: dict[str, Any] = {
    "seeds": [0, 1, 2],
    "duration_s": 1.5,
    "pulse_start_s": 0.5,
    "pulse_duration_s": 0.02,
    "pulse_weight_multiple": 2.0,
    "pulse_direction": [0.0, 1.0, 0.0],
    "sample_every_steps": 100,
    "descending_signal": [1.0, 1.0],
    "repeat_seed": 0,
}


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite JSON number.")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be finite.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite.")
    return result


def _grid_steps(value: Any, name: str) -> tuple[float, int]:
    result = _finite_number(value, name)
    steps = round(result / DT)
    if not math.isclose(result, steps * DT, rel_tol=0.0, abs_tol=OUTPUT_TOL):
        raise ValueError(f"{name} must lie on the fixed {DT:g} s physics grid.")
    return float(steps * DT), int(steps)


def _vector(value: Any, name: str, length: int) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{name} must be a JSON list of {length} finite numbers.")
    return [_finite_number(item, f"{name}[{idx}]") for idx, item in enumerate(value)]


def validate_parameters(parameters: dict[str, Any]) -> dict[str, Any]:
    """Return explicit JSON parameters or reject an ambiguous experiment."""
    if not isinstance(parameters, dict):
        raise ValueError("parameters must be a JSON object.")
    if not all(isinstance(key, str) for key in parameters):
        raise ValueError("parameter names must be strings.")
    unknown = sorted(set(parameters) - set(DEFAULT_PARAMETERS))
    if unknown:
        raise ValueError(f"Unknown controller_interventions parameters: {unknown}")

    values = {**DEFAULT_PARAMETERS, **parameters}
    seeds_value = values["seeds"]
    if not isinstance(seeds_value, list) or not seeds_value:
        raise ValueError("seeds must be a non-empty JSON list of uint32 integers.")
    seeds: list[int] = []
    for idx, seed in enumerate(seeds_value):
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ValueError(f"seeds[{idx}] must be a uint32 integer.")
        if not 0 <= seed <= 0xFFFFFFFF:
            raise ValueError(f"seeds[{idx}] must be between 0 and 4294967295.")
        seeds.append(seed)
    if len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be unique.")

    repeat_seed = values["repeat_seed"]
    if isinstance(repeat_seed, bool) or not isinstance(repeat_seed, int):
        raise ValueError("repeat_seed must be a uint32 integer.")
    if repeat_seed not in seeds:
        raise ValueError("repeat_seed must be present in seeds.")

    duration_s, duration_steps = _grid_steps(values["duration_s"], "duration_s")
    pulse_start_s, pulse_start_step = _grid_steps(
        values["pulse_start_s"], "pulse_start_s"
    )
    pulse_duration_s, pulse_steps = _grid_steps(
        values["pulse_duration_s"], "pulse_duration_s"
    )
    if not 0.0 < duration_s <= 30.0:
        raise ValueError("duration_s must be greater than 0 and at most 30 seconds.")
    if pulse_start_step <= 0 or pulse_steps <= 0:
        raise ValueError("pulse_start_s and pulse_duration_s must each be positive.")
    pulse_end_step = pulse_start_step + pulse_steps
    if pulse_end_step >= duration_steps:
        raise ValueError("The pulse must end before the trial so post-pulse data exists.")

    sample_every_steps = values["sample_every_steps"]
    if isinstance(sample_every_steps, bool) or not isinstance(
        sample_every_steps, int
    ):
        raise ValueError("sample_every_steps must be a positive integer.")
    if sample_every_steps <= 0:
        raise ValueError("sample_every_steps must be a positive integer.")
    sample_indices = list(range(0, duration_steps, sample_every_steps))
    if not sample_indices or sample_indices[-1] != duration_steps - 1:
        sample_indices.append(duration_steps - 1)
    if not any(index < pulse_start_step for index in sample_indices):
        raise ValueError("Sampling must include at least one pre-pulse sample.")
    if not any(index >= pulse_end_step for index in sample_indices):
        raise ValueError("Sampling must include at least one post-pulse sample.")

    weight_multiple = _finite_number(
        values["pulse_weight_multiple"], "pulse_weight_multiple"
    )
    if not 0.0 <= weight_multiple <= 10.0:
        raise ValueError("pulse_weight_multiple must be between 0 and 10.")

    direction = _vector(values["pulse_direction"], "pulse_direction", 3)
    direction_norm = math.sqrt(sum(component * component for component in direction))
    if not math.isfinite(direction_norm) or direction_norm <= 0.0:
        raise ValueError("pulse_direction must be nonzero.")
    normalized_direction = [component / direction_norm for component in direction]

    signal = _vector(values["descending_signal"], "descending_signal", 2)
    if any(component < -2.0 or component > 2.0 for component in signal):
        raise ValueError("descending_signal components must be between -2 and 2.")

    return {
        "seeds": seeds,
        "duration_s": duration_s,
        "pulse_start_s": pulse_start_s,
        "pulse_duration_s": pulse_duration_s,
        "pulse_weight_multiple": weight_multiple,
        "pulse_direction": normalized_direction,
        "sample_every_steps": sample_every_steps,
        "descending_signal": signal,
        "repeat_seed": repeat_seed,
    }


def plan(parameters: dict[str, Any]) -> dict[str, Any]:
    """Describe bounded work without importing FlyGym, MuJoCo, or NumPy."""
    resolved = validate_parameters(parameters)
    factorial_trials = (
        len(CONTROLLER_CONDITIONS)
        * len(ENVIRONMENT_CONDITIONS)
        * len(resolved["seeds"])
    )
    return {
        "experiment_id": EXPERIMENT_ID,
        "experiment_version": EXPERIMENT_VERSION,
        "parameters": resolved,
        "controller_conditions": list(CONTROLLER_CONDITIONS),
        "environment_conditions": list(ENVIRONMENT_CONDITIONS),
        "factorial_trial_count": factorial_trials,
        "repeat_trial_count": 1,
        "estimated_trial_count": factorial_trials + 1,
        "estimated_physics_steps": int(
            (factorial_trials + 1) * round(resolved["duration_s"] / DT)
        ),
    }


def _load_runtime() -> SimpleNamespace:
    project_root = Path(__file__).resolve().parents[3]
    cache_dir = project_root / ".runtime" / ".cache"
    os.environ.setdefault(
        "FLYGYM_ASSET_CACHE_DIR", str(cache_dir / "flygym_assets")
    )
    os.environ.setdefault("MPLCONFIGDIR", str(cache_dir / "matplotlib"))
    os.environ.setdefault("NUMBA_CACHE_DIR", str(cache_dir / "numba"))

    import mujoco
    import numpy as np
    from flybrain.controller import (
        FastHybridTurningController,
        FastObservationReader,
    )
    from flygym import Simulation
    from flygym.anatomy import BodySegment, ContactBodiesPreset
    from flygym.compose import FlatGroundWorld
    from flygym.compose.fly import ActuatorType
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import (
        PreprogrammedSteps,
        make_locomotion_fly,
    )

    return SimpleNamespace(
        mujoco=mujoco,
        np=np,
        FastHybridTurningController=FastHybridTurningController,
        FastObservationReader=FastObservationReader,
        Simulation=Simulation,
        BodySegment=BodySegment,
        ContactBodiesPreset=ContactBodiesPreset,
        FlatGroundWorld=FlatGroundWorld,
        ActuatorType=ActuatorType,
        Rotation3D=Rotation3D,
        PreprogrammedSteps=PreprogrammedSteps,
        make_locomotion_fly=make_locomotion_fly,
    )


def _make_simulation(runtime: SimpleNamespace) -> tuple[Any, ...]:
    np = runtime.np
    fly = runtime.make_locomotion_fly(
        name="probe", add_adhesion=True, colorize=False
    )
    world = runtime.FlatGroundWorld()
    world.add_fly(
        fly,
        [0, 0, 0.8],
        runtime.Rotation3D("quat", [1, 0, 0, 0]),
        bodysegs_with_ground_contact=runtime.ContactBodiesPreset.TIBIA_TARSUS_ONLY,
        add_ground_contact_sensors=False,
    )
    sim = runtime.Simulation(world)
    preprogrammed = runtime.PreprogrammedSteps()
    body_order = fly.get_bodysegs_order()
    raw_fly_body_ids = np.asarray(
        sim._internal_bodyids_by_fly[fly.name], dtype=int
    )
    fly_body_ids = np.unique(
        raw_fly_body_ids[
            (raw_fly_body_ids >= 0) & (raw_fly_body_ids < sim.mj_model.nbody)
        ]
    )
    thorax_idx = body_order.index(runtime.BodySegment("c_thorax"))
    thorax_body_id = int(raw_fly_body_ids[thorax_idx])
    position_actuator_ids = np.asarray(
        sim._intern_actuatorids_by_type_by_fly[runtime.ActuatorType.POSITION][
            fly.name
        ],
        dtype=int,
    )
    return (
        fly,
        sim,
        preprogrammed,
        thorax_body_id,
        position_actuator_ids,
        fly_body_ids,
    )


def _body_state(
    runtime: SimpleNamespace, sim: Any, thorax_body_id: int
) -> tuple[Any, Any, float]:
    np = runtime.np
    position = sim.mj_data.xpos[thorax_body_id].copy()
    rotation = sim.mj_data.xmat[thorax_body_id].reshape(3, 3)
    up = rotation[:, 2].copy()
    tilt = np.degrees(
        np.arccos(np.clip(np.dot(up, [0.0, 0.0, 1.0]), -1.0, 1.0))
    )
    return position, up, float(tilt)


def _reset_trial(
    runtime: SimpleNamespace,
    sim: Any,
    preprogrammed: Any,
    main_controller: Any,
    full_shadow: Any,
    zero_shadow: Any,
    reader: Any,
    seed: int,
) -> None:
    sim.reset()
    main_controller.reset(seed=seed)
    full_shadow.reset(seed=seed)
    zero_shadow.reset(seed=seed)
    reader.apply(preprogrammed.default_pose, runtime.np.ones(6, dtype=bool))
    sim.warmup()


def _run_trial(
    runtime: SimpleNamespace,
    parameters: dict[str, Any],
    controller_condition: str,
    environment_condition: str,
    seed: int,
    trial_index: int,
    trial_role: str,
) -> dict[str, Any]:
    np = runtime.np
    mujoco = runtime.mujoco
    ablated = controller_condition == "reflex_output_ablated"
    (
        fly,
        sim,
        preprogrammed,
        thorax_body_id,
        actuator_ids,
        fly_body_ids,
    ) = _make_simulation(runtime)
    main_controller = runtime.FastHybridTurningController(
        sim.timestep, preprogrammed
    )
    full_shadow = runtime.FastHybridTurningController(sim.timestep, preprogrammed)
    zero_shadow = runtime.FastHybridTurningController(sim.timestep, preprogrammed)
    if ablated:
        main_controller.correction_vectors.fill(0.0)
    zero_shadow.correction_vectors.fill(0.0)
    reader = runtime.FastObservationReader(sim, fly)
    thorax_body_name = sim.mj_model.body(thorax_body_id).name
    reader_thorax_body_id = int(reader.thorax_id)
    reader_thorax_body_name = sim.mj_model.body(reader_thorax_body_id).name
    thorax_target_valid = (
        thorax_body_id == reader_thorax_body_id
        and thorax_body_name == reader_thorax_body_name
        and thorax_body_name == f"{fly.name}/c_thorax"
    )

    signal = np.asarray(parameters["descending_signal"], dtype=float)
    _reset_trial(
        runtime,
        sim,
        preprogrammed,
        main_controller,
        full_shadow,
        zero_shadow,
        reader,
        seed,
    )
    warm_observation = reader.read()
    main_controller.step(signal, *warm_observation)
    full_shadow.step(signal, *warm_observation)
    zero_shadow.step(signal, *warm_observation)
    _reset_trial(
        runtime,
        sim,
        preprogrammed,
        main_controller,
        full_shadow,
        zero_shadow,
        reader,
        seed,
    )
    if abs(sim.timestep - DT) > OUTPUT_TOL or abs(
        main_controller.timestep - DT
    ) > OUTPUT_TOL:
        raise RuntimeError(
            f"Expected physics/controller dt={DT}, got "
            f"{sim.timestep}/{main_controller.timestep}"
        )

    time_origin = float(sim.mj_data.time)
    start_position, start_up, start_tilt = _body_state(
        runtime, sim, thorax_body_id
    )
    fly_mass_sum = float(np.sum(sim.mj_model.body_mass[fly_body_ids]))
    total_model_mass = float(np.sum(sim.mj_model.body_mass))
    nonfly_mass_sum = total_model_mass - fly_mass_sum
    gravity = np.asarray(sim.mj_model.opt.gravity, dtype=float).copy()
    gravity_norm = float(np.linalg.norm(gravity))
    force_magnitude = (
        parameters["pulse_weight_multiple"] * fly_mass_sum * gravity_norm
    )
    planned_push_force = (
        np.asarray(parameters["pulse_direction"], dtype=float) * force_magnitude
    )
    applied_force = (
        planned_push_force
        if environment_condition == "thorax_lateral_y_push"
        else np.zeros(3, dtype=float)
    )
    n_steps = int(round(parameters["duration_s"] / sim.timestep))
    pulse_start_step = int(round(parameters["pulse_start_s"] / sim.timestep))
    pulse_steps = int(round(parameters["pulse_duration_s"] / sim.timestep))
    pulse_end_step = pulse_start_step + pulse_steps
    sample_every_steps = parameters["sample_every_steps"]

    trajectory: list[dict[str, Any]] = []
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
            pulse_active = (
                environment_condition == "thorax_lateral_y_push"
                and pulse_start_step <= step_idx < pulse_end_step
            )
            sim.mj_data.xfrc_applied[thorax_body_id, :] = 0.0
            if pulse_active:
                sim.mj_data.xfrc_applied[thorax_body_id, :3] = applied_force
                realized_pulse_steps.append(step_idx)

            observation = reader.read()
            main_angles, main_adhesion = main_controller.step(signal, *observation)
            full_angles, full_adhesion = full_shadow.step(signal, *observation)
            zero_angles, zero_adhesion = zero_shadow.step(signal, *observation)
            full_delta_linf = float(
                np.max(np.abs(np.asarray(full_angles) - np.asarray(zero_angles)))
            )
            main_delta_linf = float(
                np.max(np.abs(np.asarray(main_angles) - np.asarray(zero_angles)))
            )
            expected_main_angles = zero_angles if ablated else full_angles
            expected_main_adhesion = zero_adhesion if ablated else full_adhesion
            main_shadow_mismatch = float(
                np.max(
                    np.abs(
                        np.asarray(main_angles) - np.asarray(expected_main_angles)
                    )
                )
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
            work_model_units += float(
                np.sum(np.abs(actuator_force * actuator_velocity)) * sim.timestep
            )
            sim.step()
            mujoco.mj_forward(sim.mj_model, sim.mj_data)
            position, up, tilt = _body_state(runtime, sim, thorax_body_id)
            max_tilt = max(max_tilt, tilt)
            inverted_steps += int(tilt >= INVERTED_TILT_DEG)
            if step_idx % sample_every_steps == 0 or step_idx == n_steps - 1:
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
    end_position, end_up, end_tilt = _body_state(runtime, sim, thorax_body_id)
    expected_pulse_steps = (
        list(range(pulse_start_step, pulse_end_step))
        if environment_condition == "thorax_lateral_y_push"
        else []
    )
    role_suffix = "__repeat" if trial_role == "deterministic_repeat" else ""
    return {
        "trial_index": trial_index,
        "trial_id": (
            f"{controller_condition}__{environment_condition}__seed{seed}"
            f"{role_suffix}"
        ),
        "trial_role": trial_role,
        "controller_condition": controller_condition,
        "environment_condition": environment_condition,
        "seed": seed,
        "duration_s": parameters["duration_s"],
        "steps": n_steps,
        "physics_timestep_s": float(sim.timestep),
        "controller_timestep_s": float(main_controller.timestep),
        "wall_s": wall_s,
        "step_throughput_hz": n_steps / wall_s,
        "sim_realtime_factor": parameters["duration_s"] / wall_s,
        "start_position_model_units": start_position.tolist(),
        "end_position_model_units": end_position.tolist(),
        "displacement_model_units": (end_position - start_position).tolist(),
        "planar_displacement_model_units": float(
            np.linalg.norm((end_position - start_position)[:2])
        ),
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
        "main_ablation_valid": not ablated
        or max_main_output_delta <= OUTPUT_TOL,
        "planned_push_force_model_units": planned_push_force.tolist(),
        "applied_force_model_units": applied_force.tolist(),
        "applied_force_magnitude_model_units": float(np.linalg.norm(applied_force)),
        "pulse_impulse_model_units": (
            applied_force * len(realized_pulse_steps) * sim.timestep
        ).tolist(),
        "pulse_direction_world_unit": list(parameters["pulse_direction"]),
        "pulse_weight_multiple": parameters["pulse_weight_multiple"],
        "pulse_start_requested_s": parameters["pulse_start_s"],
        "pulse_duration_requested_s": parameters["pulse_duration_s"],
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
        "force_mass_scope": "sum of body_mass for unique valid nonnegative IDs from FlyGym's fly body mapping; the -1 root sentinel is excluded",
        "gravity_model_units": gravity.tolist(),
        "gravity_norm_model_units": gravity_norm,
        "start_up_vector_world": start_up.tolist(),
        "end_up_vector_world": end_up.tolist(),
        "start_tilt_deg": start_tilt,
        "end_tilt_deg": end_tilt,
        "trajectory_sample_hz_nominal": 1.0
        / (sample_every_steps * sim.timestep),
        "trajectory": trajectory,
    }


def _finite_check(value: Any, np: Any) -> bool:
    if isinstance(value, dict):
        return all(_finite_check(item, np) for item in value.values())
    if isinstance(value, list):
        return all(_finite_check(item, np) for item in value)
    if isinstance(value, (float, int)):
        return bool(np.isfinite(value))
    return True


def _scalar_deltas(first: dict[str, Any], second: dict[str, Any]) -> dict[str, float]:
    keys = (
        "planar_displacement_model_units",
        "max_body_tilt_deg",
        "inverted_duration_s",
        "position_actuator_mechanical_absolute_work_model_units",
    )
    return {key: abs(float(first[key]) - float(second[key])) for key in keys}


def _trajectory_matrix(trial: dict[str, Any], np: Any) -> Any:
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


def _paired_prefix_checks(
    parameters: dict[str, Any], trials: list[dict[str, Any]], np: Any
) -> dict[str, Any]:
    by_key = {
        (
            trial["controller_condition"],
            trial["environment_condition"],
            trial["seed"],
        ): trial
        for trial in trials
    }
    checks: dict[str, Any] = {}
    for controller in CONTROLLER_CONDITIONS:
        checks[controller] = {}
        for seed in parameters["seeds"]:
            sham = by_key[(controller, "sham", seed)]
            push = by_key[(controller, "thorax_lateral_y_push", seed)]

            def prefix(trial: dict[str, Any]) -> Any:
                return np.asarray(
                    [
                        [
                            *sample["thorax_position_model_units"],
                            *sample["thorax_up_vector_world"],
                            sample["full_correction_target_delta_linf"],
                            sample["main_correction_target_delta_linf"],
                        ]
                        for sample in trial["trajectory"]
                        if sample["t_s"] < parameters["pulse_start_s"]
                    ],
                    dtype=float,
                )

            sham_prefix = prefix(sham)
            push_prefix = prefix(push)
            if sham_prefix.shape != push_prefix.shape or sham_prefix.size == 0:
                max_delta = float("inf")
            else:
                max_delta = float(np.max(np.abs(sham_prefix - push_prefix)))
            checks[controller][str(seed)] = {
                "samples": int(sham_prefix.shape[0]),
                "position_up_and_target_delta_max_abs_delta": max_delta,
            }
    return checks


def _correction_activity_by_condition(
    trials: list[dict[str, Any]],
) -> dict[str, Any]:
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


def _paired_effects(
    parameters: dict[str, Any], trials: list[dict[str, Any]]
) -> dict[str, Any]:
    by_key = {
        (
            trial["controller_condition"],
            trial["environment_condition"],
            trial["seed"],
        ): trial
        for trial in trials
    }
    metrics = (
        "planar_displacement_model_units",
        "max_body_tilt_deg",
        "inverted_duration_s",
        "position_actuator_mechanical_absolute_work_model_units",
    )
    within_seed: dict[str, Any] = {}
    difference_in_differences: dict[str, Any] = {}
    for seed in parameters["seeds"]:
        within_seed[str(seed)] = {}
        for controller in CONTROLLER_CONDITIONS:
            push = by_key[(controller, "thorax_lateral_y_push", seed)]
            sham = by_key[(controller, "sham", seed)]
            within_seed[str(seed)][controller] = {
                metric: float(push[metric] - sham[metric]) for metric in metrics
            }
        difference_in_differences[str(seed)] = {
            metric: float(
                within_seed[str(seed)]["full"][metric]
                - within_seed[str(seed)]["reflex_output_ablated"][metric]
            )
            for metric in metrics
        }
    return {
        "within_seed_push_minus_sham": within_seed,
        "difference_in_differences": difference_in_differences,
    }


def run(
    parameters: dict[str, Any], record_trial: TrialRecorder
) -> dict[str, Any]:
    """Run the fixed 2x2 intervention and persist each finished trial promptly."""
    # Bench core passes the already validated/defaulted parameters. In
    # particular, pulse_direction is normalized exactly once during planning.
    resolved = parameters
    if not callable(record_trial):
        raise ValueError("record_trial must be callable.")
    runtime = _load_runtime()
    np = runtime.np
    trials: list[dict[str, Any]] = []
    trial_index = 0
    for controller_condition in CONTROLLER_CONDITIONS:
        for environment_condition in ENVIRONMENT_CONDITIONS:
            for seed in resolved["seeds"]:
                trial_index += 1
                trial = _run_trial(
                    runtime,
                    resolved,
                    controller_condition,
                    environment_condition,
                    seed,
                    trial_index,
                    "factorial",
                )
                record_trial(trial)
                trials.append(trial)

    trial_index += 1
    repeated = _run_trial(
        runtime,
        resolved,
        "full",
        "sham",
        resolved["repeat_seed"],
        trial_index,
        "deterministic_repeat",
    )
    record_trial(repeated)
    repeated_reference = next(
        trial
        for trial in trials
        if trial["controller_condition"] == "full"
        and trial["environment_condition"] == "sham"
        and trial["seed"] == resolved["repeat_seed"]
    )
    trials.append(repeated)

    reference_trajectory = _trajectory_matrix(repeated_reference, np)
    repeated_trajectory = _trajectory_matrix(repeated, np)
    starts = np.asarray(
        [trial["start_position_model_units"] for trial in trials]
    )
    start_up_vectors = np.asarray(
        [trial["start_up_vector_world"] for trial in trials]
    )
    start_tilts = np.asarray([trial["start_tilt_deg"] for trial in trials])
    repeat_scalar_abs_delta = _scalar_deltas(repeated_reference, repeated)
    repeat_trajectory_max_abs_delta = float(
        np.max(np.abs(reference_trajectory - repeated_trajectory))
    )
    factorial_trials = trials[:-1]
    prefix_checks = _paired_prefix_checks(resolved, factorial_trials, np)
    prefix_valid = all(
        check["position_up_and_target_delta_max_abs_delta"] <= OUTPUT_TOL
        for controller_checks in prefix_checks.values()
        for check in controller_checks.values()
    )
    validation: dict[str, Any] = {
        "all_trials_finite": all(_finite_check(trial, np) for trial in trials),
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
        "repeat_full_sham_seed_scalar_abs_delta": repeat_scalar_abs_delta,
        "repeat_full_sham_seed_trajectory_max_abs_delta": (
            repeat_trajectory_max_abs_delta
        ),
    }
    failed_checks = [
        key
        for key, passed in validation.items()
        if isinstance(passed, bool) and not passed
    ]
    if failed_checks:
        raise RuntimeError(
            "Controller intervention technical validation failed: "
            + ", ".join(failed_checks)
        )

    return {
        "experiment_id": EXPERIMENT_ID,
        "experiment_version": EXPERIMENT_VERSION,
        "purpose": "Causal force-pulse probe of the procedural FastHybridTurningController; no learning, connectome, active-inference, or agent-reasoning claim.",
        "backend": "FlyGym Simulation (MuJoCo CPU stepping)",
        "python": sys.version.split()[0],
        "mujoco": runtime.mujoco.__version__,
        "completed_trial_count": len(trials),
        "physics_units": "FlyGym positions are documented as mm; force, impulse, and actuator work remain unconverted model units. No SI or metabolic interpretation is made.",
        "resolved_pulse": {
            "environment_sham": "xfrc_applied thorax wrench held at zero; realized impulse is zero",
            "environment_push_label": "thorax_lateral_y_push",
            "environment_push_label_note": "Stable reference-condition label; the applied world direction is the explicit resolved pulse_direction parameter.",
            "world_direction_unit": list(resolved["pulse_direction"]),
            "weight_multiple": resolved["pulse_weight_multiple"],
            "start_s": resolved["pulse_start_s"],
            "duration_s": resolved["pulse_duration_s"],
            "application": "world-coordinate force at thorax body center of mass, with zero world torque",
            "magnitude": "pulse_weight_multiple * sum(body_mass for selected fly body IDs) * norm(model.opt.gravity)",
        },
        "controller_intervention": "reflex_output_ablated uses instance-local correction_vectors.fill(0), preserving CPG, gait, adhesion, observations, and actuator feedback. Matched full and zero shadows do not change MuJoCo state.",
        "inversion_definition": "thorax local-z versus world-z tilt >= 90 degrees; duration counted at physics dt. No recovery claim is inferred.",
        "provenance": {
            "controller": "flybrain.controller.FastHybridTurningController and FastObservationReader",
            "upstream_basis": "FlyGym 2.1 packaged procedural CPG/hybrid controller and stepping trajectories",
            "controller_warmup": "each controller is compiled with descending_signal and FastObservationReader.read() arrays from the real MuJoCo layout, then simulator and controllers are reset before measurement",
            "force_target_verification": "thorax ID comes from FlyGym's original body-order mapping and must match FastObservationReader.thorax_id and probe/c_thorax",
            "work_sampling": "position-actuator force and transmission velocity are refreshed by mj_forward after control application and sampled before each sim.step",
        },
        "validation_tolerance": OUTPUT_TOL,
        "validation": validation,
        "paired_pre_pulse_prefix_checks": prefix_checks,
        "correction_activity_manipulation_check": (
            _correction_activity_by_condition(factorial_trials)
        ),
        "paired_effects": _paired_effects(resolved, factorial_trials),
    }
