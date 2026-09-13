"""Run three bounded physical-landmark conditions through the local APIs.

This runner never issues ``resume``. Each condition uses a fresh reset and only
bounded ``step`` actions. Conditions are not treated as paired neural inputs
because their body poses and ray intersections can evolve differently.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Iterable
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.run_orientation_bench import HttpApi, strict_json


DEFAULT_PLAN = PROJECT_ROOT / "benchmarks" / "landmark-smoke.json"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "landmark-bench"
DEFAULT_BASE_URL = "http://127.0.0.1:8767"
EXPECTED_SCHEMA = "flybrain.landmark_bench.plan.v1"
EXPECTED_CONDITIONS = (
    ("arena_light", "normal", 1.0),
    ("sensory_dark", "normal", 0.0),
    ("zero_motor", "zero", 1.0),
)
SOURCE_PATHS = {
    "neural_runtime": PROJECT_ROOT / "flybrain" / "neural_runtime.py",
    "body_runtime": PROJECT_ROOT / "flybrain" / "runtime.py",
    "landmark_vision": PROJECT_ROOT / "flybrain" / "landmark_vision.py",
    "landmark_geometry": PROJECT_ROOT / "flybrain" / "landmark.py",
}


class LandmarkHttpApi(HttpApi):
    def get_bytes(self, path: str) -> tuple[bytes, str]:
        request = Request(self.base_url + path, headers={"Accept": "image/jpeg"}, method="GET")
        with urlopen(request, timeout=self.timeout_s) as response:
            content_type = response.headers.get_content_type()
            body = response.read()
        if content_type != "image/jpeg" or len(body) < 1000:
            raise ValueError(f"Expected a nonempty JPEG from {path}")
        return body, content_type


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _fixed_condition(value: Any, expected: tuple[str, str, float], index: int) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "id", "feedback_mode", "motor_mode", "stimulus"
    }:
        raise ValueError(f"conditions[{index}] has an invalid shape")
    expected_id, expected_motor, expected_intensity = expected
    if value["id"] != expected_id or value["feedback_mode"] != "live" or value["motor_mode"] != expected_motor:
        raise ValueError(f"conditions[{index}] must be {expected_id}/live/{expected_motor}")
    stimulus = value["stimulus"]
    if not isinstance(stimulus, dict) or set(stimulus) != {"type", "parameters"}:
        raise ValueError(f"conditions[{index}].stimulus has an invalid shape")
    parameters = stimulus["parameters"]
    if (
        stimulus["type"] != "landmark"
        or not isinstance(parameters, dict)
        or set(parameters) != {"background", "intensity"}
        or _finite(parameters["background"], "background") != 0.0
        or _finite(parameters["intensity"], "intensity") != expected_intensity
    ):
        raise ValueError(f"conditions[{index}] landmark levels differ from the fixed design")
    return json.loads(json.dumps(value, allow_nan=False))


def validate_plan(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != {
        "schema", "name", "experiment", "parameters", "research"
    }:
        raise ValueError("landmark plan has an invalid top-level shape")
    if value["schema"] != EXPECTED_SCHEMA or value["name"] != "landmark-smoke":
        raise ValueError("landmark plan schema or name is invalid")
    if value["experiment"] != "physical_landmark_sensorimotor_smoke":
        raise ValueError("landmark experiment identifier is invalid")
    parameters = value["parameters"]
    if not isinstance(parameters, dict) or set(parameters) != {
        "observation_dt_s", "condition_duration_s", "chunk_observations",
        "expected_neurons", "conditions"
    }:
        raise ValueError("landmark parameters have an invalid shape")
    dt = _finite(parameters["observation_dt_s"], "observation_dt_s")
    duration = _finite(parameters["condition_duration_s"], "condition_duration_s")
    if dt != 0.02 or duration != 2.0:
        raise ValueError("the smoke uses exactly 20 ms observations for 2.0 seconds")
    chunk = parameters["chunk_observations"]
    if isinstance(chunk, bool) or not isinstance(chunk, int) or not 1 <= chunk <= 10:
        raise ValueError("chunk_observations must be an integer from 1 to 10")
    neurons = parameters["expected_neurons"]
    if isinstance(neurons, bool) or not isinstance(neurons, int) or neurons != 166700:
        raise ValueError("expected_neurons must be the retained 166700-cell graph")
    raw_conditions = parameters["conditions"]
    if not isinstance(raw_conditions, list) or len(raw_conditions) != len(EXPECTED_CONDITIONS):
        raise ValueError("the smoke requires exactly three conditions")
    conditions = [
        _fixed_condition(item, expected, index)
        for index, (item, expected) in enumerate(zip(raw_conditions, EXPECTED_CONDITIONS, strict=True))
    ]
    research = value["research"]
    if not isinstance(research, dict):
        raise ValueError("research must be a JSON object")
    observations = round(duration / dt)
    if observations * dt != duration:
        raise ValueError("condition duration must lie on the observation grid")
    return {
        "observation_dt_s": dt,
        "condition_duration_s": duration,
        "chunk_observations": chunk,
        "expected_neurons": neurons,
        "observations_per_condition": observations,
        "conditions": conditions,
        "research": json.loads(json.dumps(research, allow_nan=False)),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def source_hashes(plan_path: Path) -> dict[str, str]:
    paths = {**SOURCE_PATHS, "plan": plan_path}
    return {name: _sha256(path.resolve()) for name, path in paths.items()}


def _proper_rotation(value: Any) -> bool:
    if not isinstance(value, list) or len(value) != 3 or any(
        not isinstance(row, list) or len(row) != 3 for row in value
    ):
        return False
    try:
        matrix = [[_finite(item, "rotation") for item in row] for row in value]
    except ValueError:
        return False
    for row in matrix:
        if not math.isclose(sum(item * item for item in row), 1.0, rel_tol=0.0, abs_tol=1e-5):
            return False
    for first, second in ((0, 1), (0, 2), (1, 2)):
        if not math.isclose(
            sum(matrix[first][axis] * matrix[second][axis] for axis in range(3)),
            0.0, rel_tol=0.0, abs_tol=1e-5,
        ):
            return False
    determinant = (
        matrix[0][0] * (matrix[1][1] * matrix[2][2] - matrix[1][2] * matrix[2][1])
        - matrix[0][1] * (matrix[1][0] * matrix[2][2] - matrix[1][2] * matrix[2][0])
        + matrix[0][2] * (matrix[1][0] * matrix[2][1] - matrix[1][1] * matrix[2][0])
    )
    return math.isclose(determinant, 1.0, rel_tol=0.0, abs_tol=1e-5)


def validate_environment(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("name") != "landmark_arena":
        raise RuntimeError("body environment is not landmark_arena")
    landmark = value.get("landmark")
    geometry = value.get("geometry")
    pose = value.get("sensor_pose")
    if not all(isinstance(item, dict) for item in (landmark, geometry, pose)):
        raise RuntimeError("landmark environment lacks geometry, observation, or sensor pose")
    config = landmark.get("config")
    if not isinstance(config, dict):
        raise RuntimeError("landmark observation lacks its exact config")
    if geometry.get("verified_matches_config") is not True:
        raise RuntimeError("compiled landmark geometry is not verified")
    if geometry.get("geom_type") != "cylinder" or geometry.get("native_contact_capable") is not True:
        raise RuntimeError("compiled landmark is not a contact-capable cylinder")
    center = config.get("center_xyz_mm")
    if center != geometry.get("center_xyz_mm"):
        raise RuntimeError("rendered cylinder center differs from sensory config")
    for key in ("radius_mm", "height_mm"):
        if not math.isclose(_finite(config.get(key), key), _finite(geometry.get(key), key), rel_tol=0.0, abs_tol=1e-9):
            raise RuntimeError(f"rendered cylinder {key} differs from sensory config")
    origin = pose.get("origin_xyz_mm")
    if not isinstance(origin, list) or len(origin) != 3 or any(
        not math.isfinite(_finite(item, "sensor origin")) for item in origin
    ):
        raise RuntimeError("sensor origin is invalid")
    if origin != landmark.get("fly_xyz_mm"):
        raise RuntimeError("sensor origin and landmark observation fly pose differ")
    if pose.get("mount") != "thorax_center_proxy" or pose.get("calibrated_eye_pose") is not False:
        raise RuntimeError("sensor mount provenance is invalid")
    if not _proper_rotation(pose.get("rotation_world_from_sensor")):
        raise RuntimeError("sensor rotation is not a proper 3x3 rotation")
    return value


def _record_action(
    api: LandmarkHttpApi,
    condition: str,
    payload: dict[str, Any],
    action_stream,
) -> dict[str, Any]:
    event: dict[str, Any] = {
        "condition": condition,
        "payload": payload,
        "requested_utc": datetime.now(UTC).isoformat(),
        "requested_monotonic": time.perf_counter(),
    }
    try:
        response = api.post_action(payload)
        event.update(
            ok=True,
            acknowledged_utc=datetime.now(UTC).isoformat(),
            acknowledged_monotonic=time.perf_counter(),
            response=response,
        )
    except Exception as error:
        event.update(
            ok=False,
            acknowledged_utc=datetime.now(UTC).isoformat(),
            acknowledged_monotonic=time.perf_counter(),
            error=f"{type(error).__name__}: {error}",
        )
        action_stream.write(json.dumps(strict_json(event), separators=(",", ":")) + "\n")
        action_stream.flush()
        raise
    action_stream.write(json.dumps(strict_json(event), separators=(",", ":")) + "\n")
    action_stream.flush()
    return response


def _capture(api: LandmarkHttpApi, output: Path, condition: str, phase: str) -> dict[str, Any]:
    records = {}
    for view, route in (
        ("close", "/api/body-frame.jpg"),
        ("arena", "/api/body-arena-frame.jpg"),
    ):
        body, content_type = api.get_bytes(route)
        filename = f"{condition}-{phase}-{view}.jpg"
        (output / filename).write_bytes(body)
        records[view] = {
            "path": filename,
            "route": route,
            "content_type": content_type,
            "bytes": len(body),
            "sha256": hashlib.sha256(body).hexdigest(),
        }
    return records


def _vector(value: Any, name: str, length: int) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise RuntimeError(f"{name} must contain {length} numbers")
    return [_finite(item, f"{name}[{index}]") for index, item in enumerate(value)]


def _decoder_only_uses_declared_fields(sample: dict[str, Any]) -> None:
    decoder = sample.get("decoder")
    if not isinstance(decoder, dict) or set(decoder) != {"forward", "turn", "body_drive"}:
        raise RuntimeError("decoder sample must contain only forward, turn, and body_drive")
    _finite(decoder["forward"], "decoder.forward")
    _finite(decoder["turn"], "decoder.turn")
    _vector(decoder["body_drive"], "decoder.body_drive", 2)
    forbidden = {key for key in decoder if "goal" in key.lower() or "target" in key.lower()}
    if forbidden:
        raise RuntimeError(f"decoder contains goal metadata: {sorted(forbidden)}")


def validate_samples(
    samples: list[dict[str, Any]],
    condition: dict[str, Any],
    experiment_id: str,
    expected_count: int,
    expected_neurons: int,
    reset_state: dict[str, Any],
    expected_source_hashes: dict[str, str],
) -> dict[str, Any]:
    if len(samples) != expected_count:
        raise RuntimeError(f"expected {expected_count} samples, received {len(samples)}")
    expected_trial = reset_state.get("trial_id")
    hit_counts: list[int] = []
    luminance_means: list[float] = []
    hashes: list[str] = []
    headings: list[float] = []
    positions: list[list[float]] = []
    tilts: list[float] = []
    rss: list[float] = []
    cpu: list[float] = []
    kernel_wall: list[float] = []
    observation_wall: list[float] = []
    body_wall: list[float] = []
    decoded_drives: list[list[float]] = []
    applied_drives: list[list[float]] = []
    decoder_forward: list[float] = []
    decoder_turn: list[float] = []
    readout_ranges: dict[str, list[float]] = {}
    prior_sequence = 0
    prior_body_time = 0.0
    prior_input_end = 0.0
    source_hash_reference = None
    intensity = float(condition["stimulus"]["parameters"]["intensity"])
    for observation_index, sample in enumerate(samples, start=1):
        if sample.get("experiment_id") != experiment_id or sample.get("trial_id") != expected_trial:
            raise RuntimeError("sample experiment or trial identity changed")
        expected_time = observation_index * 0.02
        if not math.isclose(_finite(sample.get("sim_time_s"), "sim_time_s"), expected_time, rel_tol=0.0, abs_tol=1e-9):
            raise RuntimeError("neural observation time did not advance by exact 20 ms steps")
        steps = sample.get("applied_input_steps")
        if not isinstance(steps, list) or len(steps) != 4:
            raise RuntimeError("each observation must contain four applied input steps")
        for step in steps:
            start = _finite(step.get("start_sim_time_s"), "input start")
            end = _finite(step.get("end_sim_time_s"), "input end")
            if not math.isclose(end - start, 0.005, rel_tol=0.0, abs_tol=1e-9):
                raise RuntimeError("neural input step is not exactly 5 ms")
            if not math.isclose(start, prior_input_end, rel_tol=0.0, abs_tol=1e-9):
                raise RuntimeError("neural input steps are not contiguous")
            prior_input_end = end
            stimulus = step.get("stimulus")
            if not isinstance(stimulus, dict) or stimulus.get("type") != "landmark":
                raise RuntimeError("applied input is not the physical landmark stimulus")
            supplied = stimulus.get("parameters")
            if not isinstance(supplied, dict) or _finite(supplied.get("intensity"), "intensity") != intensity:
                raise RuntimeError("applied landmark intensity differs from the condition")
            luminance = step.get("retina_luminance")
            if not isinstance(luminance, dict) or luminance.get("dtype") != "float32":
                raise RuntimeError("retinal luminance summary is missing")
            luminance_means.append(_finite(luminance.get("mean"), "luminance mean"))
            input_hash = step.get("retina_luminance_sha256")
            if not isinstance(input_hash, str) or len(input_hash) != 64:
                raise RuntimeError("retinal input hash is missing")
            hashes.append(input_hash)
            sensory = step.get("sensory_geometry")
            if not isinstance(sensory, dict):
                raise RuntimeError("raw input lacks its sensory geometry snapshot")
            validate_environment(sensory.get("environment"))
            rays = sensory.get("rays")
            if not isinstance(rays, dict) or not isinstance(rays.get("hit_receptors"), int):
                raise RuntimeError("sensory geometry lacks receptor hit counts")
            if rays.get("model") != "finite_cylinder_rays_thorax_uv_v1":
                raise RuntimeError("unexpected landmark ray model")
            hit_counts.append(rays["hit_receptors"])
        _decoder_only_uses_declared_fields(sample)
        if not isinstance(sample.get("readout_rates"), dict) or not sample["readout_rates"]:
            raise RuntimeError("sample lacks neural readout rates")
        for key, value in sample["readout_rates"].items():
            if not isinstance(key, str):
                raise RuntimeError("neural readout labels must be strings")
            readout_ranges.setdefault(key, []).append(_finite(value, f"readout {key}"))
        if any(len(values) != observation_index for values in readout_ranges.values()):
            raise RuntimeError("neural readout labels changed within the condition")
        decoder_forward.append(_finite(sample["decoder"]["forward"], "decoder forward"))
        decoder_turn.append(_finite(sample["decoder"]["turn"], "decoder turn"))
        decoded = _vector(sample["decoder"]["body_drive"], "decoded drive", 2)
        applied = _vector(sample.get("motor_applied_drive"), "applied drive", 2)
        if condition["motor_mode"] == "zero":
            if applied != [0.0, 0.0]:
                raise RuntimeError("zero_motor condition applied a nonzero motor command")
        elif applied != decoded:
            raise RuntimeError("normal motor condition did not apply the decoded drive")
        decoded_drives.append(decoded)
        applied_drives.append(applied)
        body = sample.get("body")
        if not isinstance(body, dict) or body.get("connected") is not True:
            raise RuntimeError("body acknowledgement is not connected")
        sequence = body.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != prior_sequence + 1:
            raise RuntimeError("body acknowledgement sequence is not strict and contiguous")
        prior_sequence = sequence
        body_time = _finite(body.get("sim_time_s"), "body sim time")
        if not math.isclose(body_time - prior_body_time, 0.02, rel_tol=0.0, abs_tol=1e-9):
            raise RuntimeError("body did not acknowledge an exact 20 ms advance")
        prior_body_time = body_time
        validate_environment(body.get("environment"))
        headings.append(_finite(body.get("heading_rad"), "body heading"))
        positions.append(_vector(body.get("position_mm"), "body position", 3))
        tilt = body.get("tilt_rad")
        if tilt is not None:
            tilts.append(_finite(tilt, "body tilt"))
        timing = sample.get("timing")
        resource = sample.get("resource")
        if not isinstance(timing, dict) or not isinstance(resource, dict):
            raise RuntimeError("sample lacks timing or resource evidence")
        kernel_wall.append(_finite(timing.get("kernel_wall_seconds"), "kernel wall"))
        observation_wall.append(_finite(timing.get("observation_wall_seconds"), "observation wall"))
        body_wall.append(_finite(body.get("step_wall_seconds"), "body wall"))
        rss.append(_finite(resource.get("rss_mib"), "rss"))
        cpu.append(_finite(resource.get("process_cpu_seconds"), "cpu time"))
        hashes_record = sample.get("source_hashes")
        if not isinstance(hashes_record, dict):
            raise RuntimeError("sample lacks source hashes")
        if source_hash_reference is None:
            source_hash_reference = hashes_record
        elif hashes_record != source_hash_reference:
            raise RuntimeError("service source hashes changed within the condition")
    if not math.isclose(prior_input_end, expected_count * 0.02, rel_tol=0.0, abs_tol=1e-9):
        raise RuntimeError("input time range does not span the declared condition")
    if reset_state.get("source", {}).get("neurons") != expected_neurons:
        raise RuntimeError("service did not report the complete retained graph")
    expected_service_hashes = {
        "runtime_source_sha256": expected_source_hashes["neural_runtime"],
        "landmark_vision_source_sha256": expected_source_hashes["landmark_vision"],
        "landmark_geometry_source_sha256": expected_source_hashes["landmark_geometry"],
    }
    for key, expected in expected_service_hashes.items():
        if source_hash_reference.get(key) != expected:
            raise RuntimeError(f"live service {key} differs from the frozen local source")
    start_position = _vector(reset_state.get("body", {}).get("position_mm"), "reset body position", 3)
    displacement = [positions[-1][axis] - start_position[axis] for axis in range(3)]
    movement = math.hypot(displacement[0], displacement[1])
    if not math.isfinite(movement):
        raise RuntimeError("measured planar movement is not finite")
    return {
        "observation_count": len(samples),
        "native_input_step_count": len(hashes),
        "input_hash_count": len(hashes),
        "unique_input_hash_count": len(set(hashes)),
        "hit_receptors": {"minimum": min(hit_counts), "maximum": max(hit_counts), "start": hit_counts[0], "end": hit_counts[-1]},
        "input_luminance_mean": {"minimum": min(luminance_means), "maximum": max(luminance_means), "start": luminance_means[0], "end": luminance_means[-1]},
        "decoded_drive": {
            "left_min": min(item[0] for item in decoded_drives), "left_max": max(item[0] for item in decoded_drives),
            "right_min": min(item[1] for item in decoded_drives), "right_max": max(item[1] for item in decoded_drives),
        },
        "decoded_signal": {
            "forward_min": min(decoder_forward), "forward_max": max(decoder_forward),
            "turn_min": min(decoder_turn), "turn_max": max(decoder_turn),
        },
        "readout_rate_hz_ema": {
            key: {"minimum": min(values), "maximum": max(values), "start": values[0], "end": values[-1]}
            for key, values in sorted(readout_ranges.items())
        },
        "applied_drive": {
            "left_min": min(item[0] for item in applied_drives), "left_max": max(item[0] for item in applied_drives),
            "right_min": min(item[1] for item in applied_drives), "right_max": max(item[1] for item in applied_drives),
        },
        "decoded_equals_applied": all(decoded == applied for decoded, applied in zip(decoded_drives, applied_drives, strict=True)),
        "zero_motor_applied": all(applied == [0.0, 0.0] for applied in applied_drives),
        "body": {
            "start_position_mm": start_position,
            "end_position_mm": positions[-1],
            "displacement_mm": displacement,
            "planar_movement_mm": movement,
            "heading_rad_min": min(headings),
            "heading_rad_max": max(headings),
            "heading_rad_start": headings[0],
            "heading_rad_end": headings[-1],
            "maximum_abs_tilt_rad": max((abs(value) for value in tilts), default=None),
            "last_sequence": prior_sequence,
            "final_sim_time_s": prior_body_time,
        },
        "performance_approximate": {
            "kernel_wall_seconds_sum": sum(kernel_wall),
            "observation_wall_seconds_sum": sum(observation_wall),
            "body_step_wall_seconds_sum": sum(body_wall),
            "rss_mib_min": min(rss),
            "rss_mib_max": max(rss),
            "process_cpu_seconds_change": cpu[-1] - cpu[0],
        },
        "source_hashes": source_hash_reference,
        "validation": {
            "four_5ms_inputs_per_20ms_observation": True,
            "strict_body_sequence_and_time": True,
            "compiled_geometry_and_sensor_pose": True,
            "full_graph_neuron_count": expected_neurons,
            "decoder_goal_metadata_present": False,
            "service_sources_match_frozen_local_files": True,
            "finite_measured_movement": True,
        },
    }


def run_condition(
    api: LandmarkHttpApi,
    condition: dict[str, Any],
    parameters: dict[str, Any],
    output: Path,
    action_stream,
    expected_source_hashes: dict[str, str],
) -> dict[str, Any]:
    condition_id = condition["id"]
    started = time.perf_counter()
    samples: list[dict[str, Any]] = []
    captures: dict[str, Any] = {}
    try:
        _record_action(api, condition_id, {"action": "pause"}, action_stream)
        _record_action(api, condition_id, {"action": "body_connect", "enabled": True}, action_stream)
        reset = _record_action(api, condition_id, {"action": "reset"}, action_stream)
        if reset.get("paused") is not True or not math.isclose(_finite(reset.get("sim_time_s"), "reset time"), 0.0, abs_tol=1e-9):
            raise RuntimeError("fresh reset did not return a paused zero-time neural state")
        validate_environment(reset.get("body", {}).get("environment"))
        config_request = {
            "feedback_mode": "live",
            "motor_mode": condition["motor_mode"],
        }
        configured = _record_action(
            api,
            condition_id,
            {"action": "experiment_config", "config": config_request},
            action_stream,
        )
        experiment = configured.get("experiment")
        if not isinstance(experiment, dict) or not isinstance(experiment.get("id"), str):
            raise RuntimeError("experiment_config acknowledgement lacks an ID")
        if experiment.get("feedback_mode") != "live" or experiment.get("motor_mode") != condition["motor_mode"]:
            raise RuntimeError("experiment_config acknowledgement changed the fixed mode")
        experiment_id = experiment["id"]
        _record_action(
            api,
            condition_id,
            {"action": "stimulus", "stimulus": condition["stimulus"]},
            action_stream,
        )
        captures["start"] = _capture(api, output, condition_id, "start")
        remaining = parameters["observations_per_condition"]
        while remaining:
            count = min(parameters["chunk_observations"], remaining)
            acknowledgement = _record_action(
                api,
                condition_id,
                {"action": "step", "observations": count, "experiment_id": experiment_id},
                action_stream,
            )
            if acknowledgement.get("source", {}).get("neurons") != parameters["expected_neurons"]:
                raise RuntimeError("step acknowledgement does not retain 166700 neurons")
            chunk = acknowledgement.get("step_samples")
            if not isinstance(chunk, list) or len(chunk) != count:
                raise RuntimeError("step acknowledgement lacks one raw sample per observation")
            samples.extend(chunk)
            remaining -= count
        captures["end"] = _capture(api, output, condition_id, "end")
        summary = validate_samples(
            samples,
            condition,
            experiment_id,
            parameters["observations_per_condition"],
            parameters["expected_neurons"],
            reset,
            expected_source_hashes,
        )
        summary["condition_wall_seconds"] = time.perf_counter() - started
        return {
            "condition": condition_id,
            "status": "completed",
            "experiment_config_request": config_request,
            "experiment_id": experiment_id,
            "stimulus": condition["stimulus"],
            "reset_state": reset,
            "captures": captures,
            "step_samples": samples,
            "summary": summary,
            "comparison_boundary": "Independently evolving pose and retinal geometry; inputs are not paired across conditions.",
        }
    finally:
        try:
            _record_action(api, condition_id, {"action": "pause"}, action_stream)
        except Exception:
            pass


def run_bench(api: LandmarkHttpApi, plan: dict[str, Any], plan_path: Path, output_root: Path) -> Path:
    parameters = validate_plan(plan)
    before_hashes = source_hashes(plan_path)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = output_root / f"{stamp}-{plan['name']}"
    run_dir.mkdir(parents=True, exist_ok=False)
    plan_bytes = plan_path.read_bytes()
    (run_dir / "plan.json").write_bytes(plan_bytes)
    manifest = {
        "schema": "flybrain.landmark_bench.run.v1",
        "status": "running",
        "run_id": run_dir.name,
        "created_utc": datetime.now(UTC).isoformat(),
        "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
        "source_hashes_before": before_hashes,
        "expected_neurons": parameters["expected_neurons"],
        "claim_boundary": "Pipeline smoke only; no acquisition, learning, or natural motor competence claim.",
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    results: list[dict[str, Any]] = []
    failures: list[dict[str, str]] = []
    with (run_dir / "raw-actions.jsonl").open("x", encoding="utf-8", buffering=1) as action_stream:
        for index, condition in enumerate(parameters["conditions"], start=1):
            try:
                result = run_condition(api, condition, parameters, run_dir, action_stream, before_hashes)
            except Exception as error:
                result = {
                    "condition": condition["id"],
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                    "comparison_boundary": "No paired-input inference is valid from this failed condition.",
                }
                failures.append({"condition": condition["id"], "error": result["error"]})
            results.append(result)
            (run_dir / f"condition-{index:02d}-{condition['id']}.json").write_text(
                json.dumps(strict_json(result), indent=2) + "\n", encoding="utf-8"
            )
    try:
        api.post_action({"action": "pause"})
    except Exception:
        pass
    after_hashes = source_hashes(plan_path)
    source_stable = before_hashes == after_hashes
    if not source_stable:
        failures.append({"condition": "source_integrity", "error": "source files changed during the run"})
    condition_summaries = [
        {"condition": result["condition"], **result["summary"]}
        for result in results if result.get("status") == "completed"
    ]
    summary = {
        "schema": "flybrain.landmark_bench.summary.v1",
        "run_id": run_dir.name,
        "status": "failed" if failures else "completed",
        "conditions": condition_summaries,
        "failures": failures,
        "source_hashes_before": before_hashes,
        "source_hashes_after": after_hashes,
        "source_files_stable": source_stable,
        "comparison": {
            "paired_neural_inputs": False,
            "reason": "Normal, dark, and zero-motor conditions evolve different poses and therefore can receive different geometry-derived retinal arrays.",
            "reported_quantities": "Per-condition receptor hits, luminance, readout, applied drive, body pose, timing, and resources.",
        },
        "full_graph_neurons": parameters["expected_neurons"],
        "claim_boundary": "Measured full-graph sensorimotor smoke; no orientation acquisition, learning, or natural-behavior claim.",
    }
    (run_dir / "summary.json").write_text(
        json.dumps(strict_json(summary), indent=2) + "\n", encoding="utf-8"
    )
    manifest.update(
        status=summary["status"],
        completed_utc=datetime.now(UTC).isoformat(),
        source_hashes_after=after_hashes,
        source_files_stable=source_stable,
        failures=failures,
    )
    (run_dir / "manifest.json").write_text(
        json.dumps(strict_json(manifest), indent=2) + "\n", encoding="utf-8"
    )
    if failures:
        raise RuntimeError(f"landmark benchmark failed; inspect {run_dir}")
    return run_dir


def load_plan(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("plan must be a JSON object")
    return value


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(list(argv) if argv is not None else None)
    plan_path = args.plan.resolve()
    plan = load_plan(plan_path)
    parameters = validate_plan(plan)
    if args.validate_only:
        print(json.dumps({
            "status": "valid",
            "conditions": [item["id"] for item in parameters["conditions"]],
            "observations_per_condition": parameters["observations_per_condition"],
            "steps_per_request_max": parameters["chunk_observations"],
            "live_requests_sent": False,
        }, indent=2))
        return 0
    run_dir = run_bench(
        LandmarkHttpApi(args.base_url, timeout_s=60.0),
        plan,
        plan_path,
        args.output_root.resolve(),
    )
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
