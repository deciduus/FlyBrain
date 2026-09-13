"""Run the bounded neural orientation benchmark against the local API.

The runner sends only declared sensory and experiment actions. It does not
provide a target angle as a motor command, tune gains, or infer missing state.
Each condition retains the exact API responses and history used for scoring.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
import math
from pathlib import Path
import time
from typing import Any, Protocol
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PLAN = PROJECT_ROOT / "benchmarks" / "orientation-reference.json"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "orientation-bench"
DEFAULT_BASE_URL = "http://127.0.0.1:8767"
OBSERVATION_DT_S = 0.02
MAX_HISTORY = 300


class Api(Protocol):
    def post_action(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    def get_state(self) -> dict[str, Any]: ...

    def get_history(self, limit: int) -> dict[str, Any]: ...


class HttpApi:
    def __init__(self, base_url: str, timeout_s: float = 15.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        body = None if payload is None else json.dumps(payload, separators=(",", ":")).encode("utf-8")
        headers = {"Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(self.base_url + path, data=body, headers=headers, method=method)
        with urlopen(request, timeout=self.timeout_s) as response:
            value = json.loads(response.read().decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError(f"Expected JSON object from {method} {path}")
        return value

    def post_action(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/action", payload)

    def get_state(self) -> dict[str, Any]:
        return self._request("GET", "/api/state")

    def get_history(self, limit: int) -> dict[str, Any]:
        return self._request("GET", f"/api/history?limit={int(limit)}")


def strict_json(value: Any) -> Any:
    """Reject non-finite values before raw evidence is written."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite value in API evidence")
        return value
    if isinstance(value, list):
        return [strict_json(item) for item in value]
    if isinstance(value, dict):
        return {str(key): strict_json(item) for key, item in value.items()}
    raise ValueError(f"unsupported evidence value: {type(value).__name__}")


def wrap_angle(angle_rad: float) -> float:
    """Return signed shortest angular distance in [-pi, pi]."""
    return math.atan2(math.sin(angle_rad), math.cos(angle_rad))


def validate_plan(plan: dict[str, Any]) -> dict[str, Any]:
    if plan.get("schema") != "flybrain.bench.plan.v1":
        raise ValueError("orientation plan must use flybrain.bench.plan.v1")
    parameters = plan.get("parameters")
    if not isinstance(parameters, dict):
        raise ValueError("orientation plan parameters must be an object")
    if parameters.get("stimulus_type", "beacon") not in {"beacon", "world_beacon"}:
        raise ValueError("orientation stimulus_type must be beacon or world_beacon")
    dt = parameters.get("observation_dt_s", OBSERVATION_DT_S)
    if isinstance(dt, bool) or not isinstance(dt, (int, float)) or not math.isfinite(float(dt)) or float(dt) <= 0:
        raise ValueError("observation_dt_s must be a positive finite number")
    tolerance = parameters.get("on_target_tolerance_rad")
    sustain = parameters.get("acquisition_sustain_s")
    if isinstance(tolerance, bool) or not isinstance(tolerance, (int, float)) or not 0 < float(tolerance) <= math.pi:
        raise ValueError("on_target_tolerance_rad must be in (0, pi]")
    if isinstance(sustain, bool) or not isinstance(sustain, (int, float)) or not 0 < float(sustain):
        raise ValueError("acquisition_sustain_s must be positive")
    schedules = parameters.get("cue_schedules")
    if schedules is None and isinstance(parameters.get("cue_schedule"), list):
        schedules = [{"name": "single", "segments": parameters["cue_schedule"]}]
    if not isinstance(schedules, list) or not schedules:
        raise ValueError("cue_schedules must contain one or more cue pairs")
    total_observations = 0
    for schedule in schedules:
        if not isinstance(schedule, dict) or not isinstance(schedule.get("name"), str):
            raise ValueError("each cue schedule needs a name and segments")
        cues = schedule.get("segments")
        if not isinstance(cues, list) or len(cues) != 2:
            raise ValueError("each cue schedule must contain exactly initial and changed segments")
        for cue in cues:
            if not isinstance(cue, dict) or set(cue) != {"name", "duration_s", "target_angle_rad"}:
                raise ValueError("each cue segment must contain name, duration_s, target_angle_rad")
            duration = cue["duration_s"]
            angle = cue["target_angle_rad"]
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(float(duration)) or float(duration) <= 0:
                raise ValueError("cue duration must be positive and finite")
            if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not math.isfinite(float(angle)):
                raise ValueError("cue target angle must be finite")
            observations = round(float(duration) / float(dt))
            if observations < 1 or abs(observations * float(dt) - float(duration)) > 1e-9:
                raise ValueError("cue duration must be an exact observation-grid multiple")
            total_observations += observations
    chunk = parameters.get("chunk_observations", 25)
    if isinstance(chunk, bool) or not isinstance(chunk, int) or not 1 <= chunk <= 10:
        raise ValueError("chunk_observations must be an integer from 1 to 10")
    conditions = parameters.get("conditions")
    if conditions != ["live", "fixed", "replay", "replay_zero"]:
        raise ValueError("conditions must be live, fixed, replay, replay_zero in that order")
    resolved = json.loads(json.dumps(parameters))
    resolved.pop("cue_schedule", None)
    resolved["cue_schedules"] = schedules
    resolved["total_observations"] = total_observations
    return resolved


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(float(value)) else None


def _nested(sample: dict[str, Any], key: str) -> Any:
    if key in sample:
        return sample[key]
    for parent in ("body", "body_state", "state", "observability", "feedback"):
        child = sample.get(parent)
        if isinstance(child, dict) and key in child:
            return child[key]
    return None


def extract_heading(sample: dict[str, Any]) -> float | None:
    """Return measured body heading; feedback is not a body-state substitute."""
    for parent in ("body", "body_state"):
        child = sample.get(parent)
        if isinstance(child, dict) and "heading_rad" in child:
            return _finite_number(child.get("heading_rad"))
    return _finite_number(sample.get("body_heading_rad"))


def extract_feedback_heading(sample: dict[str, Any]) -> float | None:
    feedback = sample.get("feedback")
    if isinstance(feedback, dict):
        return _finite_number(feedback.get("heading_rad"))
    return None


def extract_stimulus_target(sample: dict[str, Any]) -> float | None:
    """Read the beacon applied during this observation interval."""
    stimulus = sample.get("stimulus")
    if isinstance(stimulus, dict):
        parameters = stimulus.get("parameters")
        if isinstance(parameters, dict):
            value = _finite_number(parameters.get("beacon_angle_rad"))
            if value is not None:
                return value
    return None


def extract_sim_time(sample: dict[str, Any]) -> float | None:
    return _finite_number(_nested(sample, "sim_time_s"))


def extract_tilt_deg(sample: dict[str, Any]) -> float | None:
    for key in ("body_tilt_deg", "tilt_deg"):
        value = _finite_number(_nested(sample, key))
        if value is not None:
            return abs(value)
    tilt_rad = _finite_number(_nested(sample, "body_tilt_rad"))
    if tilt_rad is None:
        tilt_rad = _finite_number(_nested(sample, "tilt_rad"))
    return abs(math.degrees(tilt_rad)) if tilt_rad is not None else None


def extract_height_mm(sample: dict[str, Any]) -> float | None:
    for key in ("height_mm", "body_height_mm"):
        value = _finite_number(_nested(sample, key))
        if value is not None:
            return value
    return None


def stimulus_for_target(angle_rad: float, kind: str = "beacon") -> dict[str, Any]:
    return {"type": kind, "parameters": {"beacon_angle_rad": angle_rad}}


def _schedule_segments(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    elapsed = 0.0
    for schedule in parameters["cue_schedules"]:
        for index, cue in enumerate(schedule["segments"]):
            start = elapsed
            elapsed += float(cue["duration_s"])
            segments.append({
                "schedule": schedule["name"],
                "segment": cue["name"],
                "index": index,
                "start_s": start,
                "end_s": elapsed,
                "target_angle_rad": float(cue["target_angle_rad"]),
            })
    return segments


def _target_at(sim_time_s: float, segments: list[dict[str, Any]]) -> float:
    for segment in segments:
        if sim_time_s < segment["end_s"] - 1e-9:
            return segment["target_angle_rad"]
    return segments[-1]["target_angle_rad"]


def _sustained_acquisition(
    samples: list[tuple[float, float, float]],
    change_s: float,
    segment_end_s: float,
    expected_target_rad: float,
    tolerance: float,
    sustain_s: float,
    dt_s: float,
) -> float | None:
    """Find acquisition inside one changed-cue interval only.

    A sample at ``change_s`` reports the interval that just ended, so it is
    excluded.  The target carried by each sample is also checked so a later
    cue cannot satisfy an earlier acquisition window.
    """
    for index, (sim_time, error, target_rad) in enumerate(samples):
        if sim_time <= change_s + 1e-9 or sim_time > segment_end_s + 1e-9:
            continue
        if abs(wrap_angle(target_rad - expected_target_rad)) > 1e-9 or error > tolerance:
            continue
        end = sim_time
        previous_time = sim_time
        for next_time, next_error, next_target in samples[index + 1:]:
            if next_time > segment_end_s + 1e-9:
                break
            if abs(wrap_angle(next_target - expected_target_rad)) > 1e-9:
                break
            if next_time - previous_time > dt_s * 1.5 or next_error > tolerance:
                break
            end = next_time
            previous_time = next_time
            if end - sim_time + dt_s >= sustain_s:
                return sim_time - change_s
    return None


def calculate_metrics(history: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    segments = _schedule_segments(parameters)
    tolerance = float(parameters["on_target_tolerance_rad"])
    sustain_s = float(parameters["acquisition_sustain_s"])
    points: list[dict[str, float]] = []
    missing_heading = 0
    tilts: list[float] = []
    heights: list[float] = []
    failures: list[dict[str, Any]] = []
    for sample in history:
        sim_time = extract_sim_time(sample)
        heading = extract_heading(sample)
        if sim_time is None or heading is None:
            missing_heading += 1
            continue
        # The sample's stimulus describes the input applied over its just-
        # completed interval.  This handles a sample landing exactly on a
        # cue boundary without assigning it the following cue.
        target = extract_stimulus_target(sample)
        if target is None:
            target = _target_at(sim_time, segments)
        error = abs(wrap_angle(heading - target))
        points.append({"sim_time_s": sim_time, "heading_rad": heading, "target_rad": target, "error_rad": error})
        tilt = extract_tilt_deg(sample)
        if tilt is not None:
            tilts.append(tilt)
        height = extract_height_mm(sample)
        if height is not None:
            heights.append(height)
        status = sample.get("status")
        if status == "error" or sample.get("failure"):
            failures.append({"sim_time_s": sim_time, "status": status, "failure": sample.get("failure")})
    if not points:
        raise ValueError("history contains no usable heading/simulation-time samples")
    changed_segments = [segment for segment in segments if segment["index"] == 1]
    acquisitions = [
        _sustained_acquisition(
            [(point["sim_time_s"], point["error_rad"], point["target_rad"]) for point in points],
            segment["start_s"], segment["end_s"], segment["target_angle_rad"],
            tolerance, sustain_s, float(parameters["observation_dt_s"]),
        )
        for segment in changed_segments
    ]
    errors = [point["error_rad"] for point in points]
    return {
        "sample_count": len(history),
        "usable_heading_samples": len(points),
        "missing_heading_samples": missing_heading,
        "angular_mae_rad": sum(errors) / len(errors),
        "angular_mae_deg": math.degrees(sum(errors) / len(errors)),
        "on_target_fraction": sum(error <= tolerance for error in errors) / len(errors),
        "on_target_tolerance_rad": tolerance,
        "on_target_tolerance_deg": math.degrees(tolerance),
        "cue_change_sim_times_s": [segment["start_s"] for segment in changed_segments],
        "first_sustained_acquisition_s": acquisitions,
        "acquisition_reached": [value is not None for value in acquisitions],
        "acquisition_sustain_s": sustain_s,
        "max_body_tilt_deg": max(tilts) if tilts else None,
        "tilt_samples": len(tilts),
        "body_height_min_mm": min(heights) if heights else None,
        "body_height_max_mm": max(heights) if heights else None,
        "height_samples": len(heights),
        "failures": failures,
        "trajectory": points,
    }


def _source_hashes(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        if isinstance(value.get("source_hashes"), dict):
            return value["source_hashes"]
        for child in value.values():
            found = _source_hashes(child)
            if found:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _source_hashes(child)
            if found:
                return found
    return {}


def _input_hashes(samples: list[dict[str, Any]]) -> list[str]:
    hashes: list[str] = []
    for sample in samples:
        if "applied_input_steps" in sample:
            steps = sample["applied_input_steps"]
            if not isinstance(steps, list) or len(steps) != 4:
                raise ValueError("Each observation must retain all four sensory input steps")
            for step in steps:
                digest = step.get("retina_luminance_sha256") if isinstance(step, dict) else None
                if not isinstance(digest, str) or len(digest) != 64:
                    raise ValueError("A sensory input step is missing its exact array hash")
                hashes.append(digest)
            continue
        found: str | None = None
        stack: list[Any] = [sample]
        while stack:
            value = stack.pop()
            if isinstance(value, dict):
                for key, child in value.items():
                    if key in {"input_hash", "input_sha256", "retina_luminance_sha256"} and isinstance(child, str):
                        found = child
                        break
                    stack.append(child)
                if found is not None:
                    break
            elif isinstance(value, list):
                stack.extend(value)
        if found is not None:
            hashes.append(found)
    return hashes


def _record_action(api: Api, payload: dict[str, Any], actions: list[dict[str, Any]]) -> dict[str, Any]:
    requested = time.perf_counter()
    event: dict[str, Any] = {"payload": payload, "requested_monotonic": requested}
    actions.append(event)
    try:
        response = api.post_action(payload)
    except Exception as error:
        event.update({"ok": False, "error": str(error), "acknowledged_monotonic": time.perf_counter()})
        raise
    event.update({"ok": True, "ack": response, "acknowledged_monotonic": time.perf_counter()})
    return response


def _state_at_reset(state: dict[str, Any]) -> None:
    if state.get("paused") is False:
        raise RuntimeError("reset did not leave the experiment paused")
    sim_time = _finite_number(state.get("sim_time_s"))
    if sim_time is not None and abs(sim_time) > 1e-9:
        raise RuntimeError(f"reset did not return sim_time_s=0: {sim_time}")


def run_condition(
    api: Api,
    condition: str,
    parameters: dict[str, Any],
    replay_headings: list[float] | None = None,
    action_log: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    actions = action_log if action_log is not None else []
    _record_action(api, {"action": "pause"}, actions)
    _record_action(api, {"action": "body_connect", "enabled": True}, actions)
    reset = _record_action(api, {"action": "reset"}, actions)
    _state_at_reset(reset)
    config: dict[str, Any] = {
        "feedback_mode": "live" if condition == "live" else "fixed" if condition == "fixed" else "replay",
        "motor_mode": "zero" if condition == "replay_zero" else "normal",
    }
    if condition == "fixed":
        config["fixed_heading_rad"] = 0.0
    if condition in {"replay", "replay_zero"}:
        if replay_headings is None:
            raise ValueError("replay condition requires headings from the paired live condition")
        config["replay_headings"] = replay_headings
    config_ack = _record_action(api, {"action": "experiment_config", "config": config}, actions)
    experiment = config_ack.get("experiment")
    if not isinstance(experiment, dict) or not isinstance(experiment.get("id"), str) or not experiment["id"]:
        raise ValueError("experiment_config acknowledgement lacks experiment.id")
    experiment_id = experiment["id"]
    total = int(parameters["total_observations"])
    chunk = int(parameters["chunk_observations"])
    observations_done = 0
    step_acks: list[dict[str, Any]] = []
    step_samples: list[dict[str, Any]] = []
    for schedule in parameters["cue_schedules"]:
        for cue in schedule["segments"]:
            _record_action(api, {"action": "stimulus", "stimulus": stimulus_for_target(
                float(cue["target_angle_rad"]), parameters.get("stimulus_type", "beacon"))}, actions)
            phase_observations = round(float(cue["duration_s"]) / float(parameters["observation_dt_s"]))
            remaining = phase_observations
            while remaining:
                count = min(chunk, remaining)
                ack = _record_action(api, {"action": "step", "observations": count, "experiment_id": experiment_id}, actions)
                step_acks.append(ack)
                samples = ack.get("step_samples")
                if not isinstance(samples, list) or len(samples) != count:
                    raise ValueError("step acknowledgement must contain one step_samples item per observation")
                step_samples.extend(samples)
                observations_done += count
                remaining -= count
    pause_ack = _record_action(api, {"action": "pause"}, actions)
    history = step_samples
    metrics = calculate_metrics(history, parameters)
    return {
        "condition": condition,
        "config": config,
        "config_ack": config_ack,
        "experiment_id": experiment_id,
        "observations_requested": total,
        "observations_acked": observations_done,
        "step_ack_count": len(step_acks),
        "final_step_ack": step_acks[-1] if step_acks else None,
        "pause_ack": pause_ack,
        "step_samples": step_samples,
        "metrics": metrics,
        "actions": actions,
        "source_hashes": _source_hashes({"config_ack": config_ack, "step_samples": step_samples}),
    }


def _attempt_path(run_dir: Path, index: int, condition: str) -> Path:
    path = run_dir / f"attempt-{index:02d}-{condition}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def run_bench(api: Api, plan: dict[str, Any], output_root: Path) -> Path:
    parameters = validate_plan(plan)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = output_root / f"{stamp}-{plan['name']}"
    run_dir.mkdir(parents=True, exist_ok=False)
    plan_bytes = json.dumps(plan, indent=2, sort_keys=True).encode("utf-8")
    (run_dir / "plan.json").write_bytes(plan_bytes + b"\n")
    aggregate: dict[str, Any] = {"schema": "flybrain.orientation.aggregate.v1", "conditions": [], "failures": []}
    live_headings: list[float] | None = None
    live_input_hashes: list[str] | None = None
    for index, condition in enumerate(parameters["conditions"], start=1):
        action_log: list[dict[str, Any]] = []
        try:
            result = run_condition(api, condition, parameters, live_headings, action_log)
            if condition == "live":
                live_headings = [extract_feedback_heading(sample) for sample in result["step_samples"]]
                if any(value is None for value in live_headings):
                    raise ValueError("paired live step_samples lack a complete feedback.heading_rad sequence")
                live_headings = [float(value) for value in live_headings]
                live_input_hashes = _input_hashes(result["step_samples"])
            elif condition in {"replay", "replay_zero"} and live_input_hashes:
                replay_hashes = _input_hashes(result["step_samples"])
                result["paired_replay_input_hashes"] = {
                    "available": bool(replay_hashes and len(replay_hashes) == len(live_input_hashes)),
                    "exact_match": bool(replay_hashes and replay_hashes == live_input_hashes),
                    "live_count": len(live_input_hashes),
                    "replay_count": len(replay_hashes),
                }
            result["status"] = "completed"
            aggregate["conditions"].append({"condition": condition, "status": "completed", "metrics": result["metrics"]})
        except Exception as error:
            result = {"condition": condition, "status": "failed", "error": str(error), "actions": action_log}
            aggregate["failures"].append({"condition": condition, "error": str(error)})
        strict = strict_json(result)
        _attempt_path(run_dir, index, condition).write_text(json.dumps(strict, indent=2) + "\n", encoding="utf-8")
    aggregate["status"] = "completed" if not aggregate["failures"] else "failed"
    aggregate["plan_sha256"] = hashlib.sha256(plan_bytes + b"\n").hexdigest()
    aggregate["generated_utc"] = datetime.now(UTC).isoformat()
    (run_dir / "results.json").write_text(json.dumps(strict_json(aggregate), indent=2) + "\n", encoding="utf-8")
    if aggregate["failures"]:
        raise RuntimeError(f"orientation benchmark had failed conditions: {aggregate['failures']}")
    return run_dir


def load_plan(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("plan must be a JSON object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    args = parser.parse_args()
    run_dir = run_bench(HttpApi(args.base_url), load_plan(args.plan), args.output_root)
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
