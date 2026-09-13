"""Reproducible open-loop direction calibration for the current FlyGym body.

The plan is validated and hashed before any simulation is constructed. Each
trial receives a fresh body, controller, and fixed drive; neither target bearing
nor neural output enters this calibration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
DEFAULT_PLAN = PROJECT_ROOT / "benchmarks" / "motor-calibration.json"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "motor-calibration"
EXPECTED_SCHEMA = "flybrain.motor_calibration.plan.v1"
EXPECTED_DT_S = 1e-4
EXPECTED_CASE_IDS = {
    "zero",
    "straight",
    "left_side_stronger",
    "right_side_stronger",
}
PLAN_KEYS = {
    "schema",
    "plan_id",
    "physics_timestep_s",
    "controller_seed",
    "trial_duration_s",
    "sample_interval_s",
    "transient_window_s",
    "settled_window_s",
    "direction_threshold_rad_s",
    "repeat_trajectory_tolerance",
    "cases",
    "research",
}
CASE_KEYS = {"id", "drive", "repeats"}


def _number(value: Any, name: str, *, minimum: float | None = None) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite JSON number.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite.")
    if minimum is not None and result < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return result


def _grid_steps(value: Any, name: str, dt: float) -> tuple[float, int]:
    resolved = _number(value, name, minimum=dt)
    steps = round(resolved / dt)
    if not math.isclose(resolved, steps * dt, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"{name} must lie on the {dt:g} s physics grid.")
    return float(steps * dt), int(steps)


def _window(value: Any, name: str, duration: float) -> list[float]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} must contain [start_s, end_s].")
    start = _number(value[0], f"{name}[0]", minimum=0.0)
    end = _number(value[1], f"{name}[1]", minimum=0.0)
    if not 0.0 <= start < end <= duration:
        raise ValueError(f"{name} must be ordered and inside the trial.")
    return [start, end]


def validate_plan(raw: dict[str, Any]) -> dict[str, Any]:
    """Return a normalized strict plan before any expensive imports or work."""
    if not isinstance(raw, dict):
        raise ValueError("The calibration plan must be a JSON object.")
    unknown = sorted(set(raw) - PLAN_KEYS)
    missing = sorted(PLAN_KEYS - set(raw))
    if unknown or missing:
        raise ValueError(f"Plan keys invalid; missing={missing}, unknown={unknown}.")
    if raw["schema"] != EXPECTED_SCHEMA:
        raise ValueError(f"schema must be {EXPECTED_SCHEMA!r}.")
    if not isinstance(raw["plan_id"], str) or not raw["plan_id"].strip():
        raise ValueError("plan_id must be a nonempty string.")
    dt = _number(raw["physics_timestep_s"], "physics_timestep_s", minimum=1e-9)
    if not math.isclose(dt, EXPECTED_DT_S, rel_tol=0.0, abs_tol=1e-15):
        raise ValueError(f"physics_timestep_s is fixed at {EXPECTED_DT_S:g}.")
    seed = raw["controller_seed"]
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 0xFFFFFFFF:
        raise ValueError("controller_seed must be a uint32 integer.")
    duration, duration_steps = _grid_steps(raw["trial_duration_s"], "trial_duration_s", dt)
    if duration > 10.0:
        raise ValueError("trial_duration_s must be at most 10 seconds.")
    sample_interval, sample_steps = _grid_steps(
        raw["sample_interval_s"], "sample_interval_s", dt
    )
    if sample_steps > duration_steps:
        raise ValueError("sample_interval_s cannot exceed trial_duration_s.")
    transient = _window(raw["transient_window_s"], "transient_window_s", duration)
    settled = _window(raw["settled_window_s"], "settled_window_s", duration)
    if transient[1] > settled[0]:
        raise ValueError("Transient and settled windows must not overlap.")
    threshold = _number(
        raw["direction_threshold_rad_s"], "direction_threshold_rad_s", minimum=0.0
    )
    tolerance = _number(
        raw["repeat_trajectory_tolerance"],
        "repeat_trajectory_tolerance",
        minimum=0.0,
    )
    if tolerance > 1e-6:
        raise ValueError("repeat_trajectory_tolerance must be at most 1e-6.")

    raw_cases = raw["cases"]
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("cases must be a nonempty list.")
    cases: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, case in enumerate(raw_cases):
        if not isinstance(case, dict) or set(case) != CASE_KEYS:
            raise ValueError(f"cases[{index}] must contain exactly {sorted(CASE_KEYS)}.")
        case_id = case["id"]
        if not isinstance(case_id, str) or case_id not in EXPECTED_CASE_IDS:
            raise ValueError(f"cases[{index}].id is not a declared calibration case.")
        if case_id in seen:
            raise ValueError(f"Duplicate case id {case_id!r}.")
        seen.add(case_id)
        drive = case["drive"]
        if not isinstance(drive, list) or len(drive) != 2:
            raise ValueError(f"cases[{index}].drive must contain two amplitudes.")
        resolved_drive = [
            _number(item, f"cases[{index}].drive[{side}]", minimum=0.0)
            for side, item in enumerate(drive)
        ]
        if any(item > 1.4 for item in resolved_drive):
            raise ValueError("Drive amplitudes must be within the runtime's 0..1.4 bound.")
        repeats = case["repeats"]
        if isinstance(repeats, bool) or not isinstance(repeats, int) or not 1 <= repeats <= 4:
            raise ValueError("Each repeats value must be an integer from 1 through 4.")
        cases.append({"id": case_id, "drive": resolved_drive, "repeats": repeats})
    if seen != EXPECTED_CASE_IDS:
        raise ValueError(f"Cases must be exactly {sorted(EXPECTED_CASE_IDS)}.")
    expected_drives = {
        "zero": [0.0, 0.0],
        "straight": [1.0, 1.0],
        "left_side_stronger": [1.0, 0.5],
        "right_side_stronger": [0.5, 1.0],
    }
    for case in cases:
        if case["drive"] != expected_drives[case["id"]]:
            raise ValueError(f"{case['id']} drive is fixed at {expected_drives[case['id']]!r}.")
    research = raw["research"]
    if not isinstance(research, dict):
        raise ValueError("research must be a JSON object.")
    forbidden = {key for key in research if "target" in str(key).lower()}
    if forbidden:
        raise ValueError(f"Target-dependent fields are forbidden: {sorted(forbidden)}.")
    return {
        "schema": EXPECTED_SCHEMA,
        "plan_id": raw["plan_id"],
        "physics_timestep_s": dt,
        "controller_seed": seed,
        "trial_duration_s": duration,
        "sample_interval_s": sample_interval,
        "transient_window_s": transient,
        "settled_window_s": settled,
        "direction_threshold_rad_s": threshold,
        "repeat_trajectory_tolerance": tolerance,
        "cases": cases,
        "research": json.loads(json.dumps(research, allow_nan=False)),
    }


def unwrap_yaw(previous_wrapped: float, current_wrapped: float, previous_unwrapped: float) -> float:
    """Continue a wrapped heading without introducing a +/-pi discontinuity."""
    delta = math.atan2(
        math.sin(current_wrapped - previous_wrapped),
        math.cos(current_wrapped - previous_wrapped),
    )
    return previous_unwrapped + delta


def direction_label(rate_rad_s: float, threshold_rad_s: float) -> str:
    if rate_rad_s > threshold_rad_s:
        return "positive_yaw_toward_world_positive_y"
    if rate_rad_s < -threshold_rad_s:
        return "negative_yaw_toward_world_negative_y"
    return "below_predeclared_direction_threshold"


def _linear_slope(samples: list[dict[str, Any]], key: str) -> float:
    times = [float(item["sim_time_s"]) for item in samples]
    values = [float(item[key]) for item in samples]
    mean_t = sum(times) / len(times)
    mean_v = sum(values) / len(values)
    denominator = sum((value - mean_t) ** 2 for value in times)
    if denominator <= 0.0:
        raise RuntimeError("A measurement window needs at least two distinct timestamps.")
    return sum((t - mean_t) * (v - mean_v) for t, v in zip(times, values, strict=True)) / denominator


def summarize_trial(
    samples: list[dict[str, Any]],
    transient_window: list[float],
    settled_window: list[float],
    threshold_rad_s: float,
) -> dict[str, Any]:
    """Summarize yaw, tilt, and displacement from recorded simulator samples."""
    if len(samples) < 2:
        raise RuntimeError("At least two samples are required.")
    if any(
        not math.isfinite(float(value))
        for sample in samples
        for key in ("sim_time_s", "yaw_rad_unwrapped", "tilt_deg")
        for value in [sample[key]]
    ):
        raise RuntimeError("Samples contain nonfinite time, yaw, or tilt.")
    transient = [
        item for item in samples
        if transient_window[0] <= item["sim_time_s"] <= transient_window[1]
    ]
    settled = [
        item for item in samples
        if settled_window[0] <= item["sim_time_s"] <= settled_window[1]
    ]
    if len(transient) < 2 or len(settled) < 2:
        raise RuntimeError("Sampling did not cover both measurement windows.")
    start = samples[0]
    end = samples[-1]
    displacement = [
        float(end["position_mm"][index] - start["position_mm"][index])
        for index in range(3)
    ]
    settled_rate = _linear_slope(settled, "yaw_rad_unwrapped")
    return {
        "net_yaw_change_rad": float(end["yaw_rad_unwrapped"] - start["yaw_rad_unwrapped"]),
        "transient_yaw_rate_rad_s": _linear_slope(transient, "yaw_rad_unwrapped"),
        "settled_yaw_rate_rad_s": settled_rate,
        "effective_settled_direction": direction_label(settled_rate, threshold_rad_s),
        "maximum_tilt_deg": max(float(item["tilt_deg"]) for item in samples),
        "settled_mean_tilt_deg": sum(float(item["tilt_deg"]) for item in settled) / len(settled),
        "displacement_mm": displacement,
        "planar_displacement_mm": math.hypot(displacement[0], displacement[1]),
        "sample_count": len(samples),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_head() -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=PROJECT_ROOT,
        capture_output=True, text=True, check=False,
    )
    value = result.stdout.strip()
    return value if result.returncode == 0 and value else None


def _body_sample(sim: Any, thorax_id: int, time_origin: float) -> dict[str, Any]:
    import numpy as np

    position = sim.mj_data.xpos[thorax_id].copy()
    rotation = sim.mj_data.xmat[thorax_id].reshape(3, 3)
    wrapped = math.atan2(float(rotation[1, 0]), float(rotation[0, 0]))
    up = rotation[:, 2].copy()
    tilt = math.degrees(
        math.acos(float(np.clip(np.dot(up, [0.0, 0.0, 1.0]), -1.0, 1.0)))
    )
    return {
        "sim_time_s": float(sim.mj_data.time - time_origin),
        "position_mm": [float(value) for value in position],
        "yaw_rad_wrapped": wrapped,
        "tilt_deg": tilt,
        "up_world": [float(value) for value in up],
    }


def _run_trial(plan: dict[str, Any], case: dict[str, Any], repeat_index: int) -> dict[str, Any]:
    import flygym
    import mujoco
    import numpy as np
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flygym import Simulation
    from flygym.anatomy import BodySegment, ContactBodiesPreset
    from flygym.compose import FlatGroundWorld
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly

    fly = make_locomotion_fly(name="motor_probe", add_adhesion=True, colorize=False)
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
    controller = FastHybridTurningController(sim.timestep, preprogrammed)
    reader = FastObservationReader(sim, fly)
    # Compile the actual controller signature before the measured reset.
    controller.step(np.asarray(case["drive"], dtype=float), *reader.read())
    sim.reset()
    controller.reset(seed=plan["controller_seed"])
    reader.apply(preprogrammed.default_pose, np.ones(6, dtype=bool))
    sim.warmup()
    if not math.isclose(float(sim.timestep), EXPECTED_DT_S, rel_tol=0.0, abs_tol=1e-15):
        raise RuntimeError(f"Unexpected FlyGym timestep {sim.timestep!r}.")
    thorax_order_index = fly.get_bodysegs_order().index(BodySegment("c_thorax"))
    thorax_id = int(sim._internal_bodyids_by_fly[fly.name][thorax_order_index])
    if thorax_id != int(reader.thorax_id):
        raise RuntimeError("Thorax body mapping disagrees with the runtime reader.")
    drive = np.asarray(case["drive"], dtype=float)
    total_steps = round(plan["trial_duration_s"] / sim.timestep)
    sample_steps = round(plan["sample_interval_s"] / sim.timestep)
    time_origin = float(sim.mj_data.time)
    samples: list[dict[str, Any]] = []
    initial = _body_sample(sim, thorax_id, time_origin)
    initial["step_index"] = 0
    initial["yaw_rad_unwrapped"] = initial["yaw_rad_wrapped"]
    samples.append(initial)
    previous_wrapped = initial["yaw_rad_wrapped"]
    previous_unwrapped = initial["yaw_rad_unwrapped"]
    wall_started = time.perf_counter()
    try:
        for step_index in range(1, total_steps + 1):
            joint_angles, adhesion = controller.step(drive, *reader.read())
            reader.apply(joint_angles, adhesion)
            sim.step()
            if step_index % sample_steps == 0 or step_index == total_steps:
                sample = _body_sample(sim, thorax_id, time_origin)
                sample["step_index"] = step_index
                sample["yaw_rad_unwrapped"] = unwrap_yaw(
                    previous_wrapped, sample["yaw_rad_wrapped"], previous_unwrapped
                )
                previous_wrapped = sample["yaw_rad_wrapped"]
                previous_unwrapped = sample["yaw_rad_unwrapped"]
                samples.append(sample)
    finally:
        if hasattr(sim, "close"):
            sim.close()
    wall_s = time.perf_counter() - wall_started
    summary = summarize_trial(
        samples,
        plan["transient_window_s"],
        plan["settled_window_s"],
        plan["direction_threshold_rad_s"],
    )
    return {
        "trial_id": f"{case['id']}-repeat-{repeat_index}",
        "case_id": case["id"],
        "repeat_index": repeat_index,
        "controller_seed": plan["controller_seed"],
        "drive": list(case["drive"]),
        "drive_semantics": {"index_0": "left legs lf/lm/lh", "index_1": "right legs rf/rm/rh"},
        "physics_timestep_s": float(EXPECTED_DT_S),
        "controller_timestep_s": float(EXPECTED_DT_S),
        "duration_s": plan["trial_duration_s"],
        "wall_s": wall_s,
        "realtime_factor": plan["trial_duration_s"] / wall_s,
        "thorax_body_id": thorax_id,
        "thorax_body_name": "motor_probe/c_thorax",
        "samples": samples,
        "summary": summary,
    }


def _trajectory_values(trial: dict[str, Any]) -> list[float]:
    values: list[float] = []
    for sample in trial["samples"]:
        values.extend(float(value) for value in sample["position_mm"])
        values.extend(
            [
                float(sample["yaw_rad_wrapped"]),
                float(sample["yaw_rad_unwrapped"]),
                float(sample["tilt_deg"]),
            ]
        )
    return values


def _analyze(plan: dict[str, Any], trials: list[dict[str, Any]]) -> dict[str, Any]:
    by_case: dict[str, list[dict[str, Any]]] = {}
    for trial in trials:
        by_case.setdefault(trial["case_id"], []).append(trial)
    repeat_checks: dict[str, Any] = {}
    tolerance = plan["repeat_trajectory_tolerance"]
    for case_id, records in by_case.items():
        reference = _trajectory_values(records[0])
        deltas = []
        for record in records[1:]:
            candidate = _trajectory_values(record)
            if len(candidate) != len(reference):
                raise RuntimeError(f"Repeat sample count changed for {case_id}.")
            deltas.append(max((abs(a - b) for a, b in zip(reference, candidate, strict=True)), default=0.0))
        maximum = max(deltas, default=0.0)
        if maximum > tolerance:
            raise RuntimeError(f"{case_id} repeat trajectory delta {maximum} exceeds {tolerance}.")
        repeat_checks[case_id] = {
            "repeat_count": len(records),
            "maximum_recorded_scalar_delta": maximum,
            "tolerance": tolerance,
            "passed": True,
        }
    representative = {key: records[0] for key, records in by_case.items()}
    left_rate = representative["left_side_stronger"]["summary"]["settled_yaw_rate_rad_s"]
    right_rate = representative["right_side_stronger"]["summary"]["settled_yaw_rate_rad_s"]
    mirror_opposite_sign = left_rate * right_rate < 0.0
    return {
        "case_summaries": {
            case_id: {
                "drive": record["drive"],
                **record["summary"],
            }
            for case_id, record in representative.items()
        },
        "mirror_comparison": {
            "left_side_stronger_settled_yaw_rate_rad_s": left_rate,
            "right_side_stronger_settled_yaw_rate_rad_s": right_rate,
            "opposite_sign": mirror_opposite_sign,
            "rate_sum_rad_s": left_rate + right_rate,
            "interpretation": (
                "Mirrored side amplitudes produced opposite physical yaw signs."
                if mirror_opposite_sign
                else "Mirrored side amplitudes did not produce opposite settled yaw signs."
            ),
        },
        "repeat_validation": repeat_checks,
        "technical_validation": {
            "all_trials_present": len(trials) == sum(case["repeats"] for case in plan["cases"]),
            "all_values_finite": all(
                math.isfinite(value)
                for trial in trials
                for value in _trajectory_values(trial)
            ),
            "fresh_body_per_trial": True,
            "target_dependent_commands_used": False,
        },
    }


def _write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _source_manifest(plan_path: Path) -> dict[str, Any]:
    import importlib.metadata
    import inspect
    import flygym
    import mujoco
    import flybrain.controller as controller_module
    from flygym_demo.complex_terrain import HybridTurningController

    source_paths = {
        "plan": plan_path.resolve(),
        "runner": Path(__file__).resolve(),
        "fast_controller": Path(controller_module.__file__).resolve(),
        "body_runtime": PROJECT_ROOT / "flybrain" / "runtime.py",
        "flygym_upstream_controller": Path(
            inspect.getsourcefile(HybridTurningController) or ""
        ).resolve(),
    }
    return {
        "git_head": _git_head(),
        "python": sys.version.split()[0],
        "flygym": importlib.metadata.version("flygym"),
        "mujoco": mujoco.__version__,
        "sources": {
            name: {"path": str(path), "sha256": _sha256(path)}
            for name, path in source_paths.items()
        },
    }


def run(plan_path: Path, output_root: Path) -> Path:
    os.environ.setdefault(
        "FLYGYM_ASSET_CACHE_DIR", str(PROJECT_ROOT / ".runtime" / ".cache" / "flygym_assets")
    )
    os.environ.setdefault("MPLCONFIGDIR", str(PROJECT_ROOT / ".runtime" / ".cache" / "matplotlib"))
    os.environ.setdefault("NUMBA_CACHE_DIR", str(PROJECT_ROOT / ".runtime" / ".cache" / "numba"))
    raw_bytes = plan_path.read_bytes()
    raw_plan = json.loads(raw_bytes)
    plan = validate_plan(raw_plan)
    run_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + f"-{time.time_ns() % 1_000_000_000:09d}Z"
    run_dir = output_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    _write_json(run_dir / "resolved-plan.json", plan)
    manifest = {
        "schema": "flybrain.motor_calibration.run.v1",
        "run_id": run_id,
        "status": "running",
        "raw_plan_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "trial_count_planned": sum(case["repeats"] for case in plan["cases"]),
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "provenance": _source_manifest(plan_path),
    }
    _write_json(run_dir / "manifest.json", manifest)
    trials: list[dict[str, Any]] = []
    try:
        with (run_dir / "raw-trials.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
            for case in plan["cases"]:
                for repeat_index in range(case["repeats"]):
                    trial = _run_trial(plan, case, repeat_index)
                    stream.write(json.dumps(trial, separators=(",", ":"), allow_nan=False) + "\n")
                    stream.flush()
                    trials.append(trial)
                    print(f"completed {trial['trial_id']}: {trial['summary']['effective_settled_direction']}", flush=True)
        analysis = _analyze(plan, trials)
        checks = analysis["technical_validation"]
        required_true = (
            checks["all_trials_present"],
            checks["all_values_finite"],
            checks["fresh_body_per_trial"],
        )
        if not all(required_true) or checks["target_dependent_commands_used"]:
            raise RuntimeError(f"Technical validation failed: {checks}")
        report = {
            "schema": "flybrain.motor_calibration.report.v1",
            "run_id": run_id,
            "plan_id": plan["plan_id"],
            "analysis": analysis,
            "trial_count": len(trials),
            "claim_boundary": "Open-loop calibration of the current procedural FlyGym gait; no neural, learning, or natural-motor claim.",
        }
        _write_json(run_dir / "report.json", report)
        manifest.update(status="completed", completed_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        _write_json(run_dir / "manifest.json", manifest)
    except Exception as exc:
        manifest.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        _write_json(run_dir / "manifest.json", manifest)
        raise
    return run_dir


def main(argv: Iterable[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    args = parser.parse_args(list(argv) if argv is not None else None)
    output = run(args.plan.resolve(), args.output_root.resolve())
    print(output)


if __name__ == "__main__":
    main()
