"""Record a fixed, body-off directional calibration of the pinned MaleCNS model.

The run deliberately has no fitting step: canonical bearings and side-population
controls are declared in a plan before NativeBrain is constructed.  Held-out
bearings are recorded in the plan but are never evaluated by this script.
"""

from __future__ import annotations

import argparse
import copy
from datetime import UTC, datetime
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from types import SimpleNamespace
from typing import Any
import uuid

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from flybrain.brain_probe import (  # noqa: E402
    _bounded_indexes,
    array_sha256,
    file_sha256,
    import_native_brain,
    resolve_retina_sides,
    state_fingerprint,
)
from flybrain.neural_runtime import (  # noqa: E402
    FixedReadoutDecoder,
    NeuralRuntime,
    NEURAL_STEP_MS,
    OBSERVATION_INTERVAL_MS,
    STEPS_PER_OBSERVATION,
    validate_stimulus,
)


PLAN_SCHEMA = "flybrain.neural_calibration.plan.v1"
RUN_SCHEMA = "flybrain.neural_calibration.run.v1"
EXPECTED_BEARINGS_DEG = [-180, -135, -90, -45, 0, 45, 90, 135]
EXPECTED_REPEAT_BEARINGS_DEG = [-90, 90, -45, 45]
EXPECTED_HELD_OUT_DEG = [-157.5, -112.5, -67.5, -22.5, 22.5, 67.5, 112.5, 157.5]


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def json_ready(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [json_ready(item) for item in value]
    return value


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(json_ready(value), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def strict_json(path: Path) -> dict[str, Any]:
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key {key!r} in {path}")
            result[key] = value
        return result

    value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)
    if not isinstance(value, dict):
        raise ValueError("plan must be a JSON object")
    return value


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be a finite number")
    return float(value)


def load_plan(path: Path) -> dict[str, Any]:
    plan = strict_json(path)
    if set(plan) != {"schema", "name", "parameters", "research"}:
        raise ValueError("plan must contain exactly schema, name, parameters, and research")
    if plan["schema"] != PLAN_SCHEMA:
        raise ValueError(f"plan schema must be {PLAN_SCHEMA}")
    if not isinstance(plan["name"], str) or not plan["name"]:
        raise ValueError("plan name must be a nonempty string")
    parameters = plan["parameters"]
    required = {
        "duration_s", "observation_interval_ms", "neural_step_ms", "late_window_s",
        "background_luminance", "beacon_intensity", "beacon_width", "lamina_bias",
        "bearings_deg", "repeated_mirrored_bearings_deg", "reserved_held_out_bearings_deg",
    }
    if not isinstance(parameters, dict) or set(parameters) != required:
        raise ValueError(f"plan parameters must contain exactly {sorted(required)}")
    if [_finite(item, "bearing") for item in parameters["bearings_deg"]] != EXPECTED_BEARINGS_DEG:
        raise ValueError("canonical bearings must remain the predeclared eight values")
    if [_finite(item, "repeated mirror bearing") for item in parameters["repeated_mirrored_bearings_deg"]] != EXPECTED_REPEAT_BEARINGS_DEG:
        raise ValueError("repeated mirrored bearings must remain predeclared")
    if [_finite(item, "held-out bearing") for item in parameters["reserved_held_out_bearings_deg"]] != EXPECTED_HELD_OUT_DEG:
        raise ValueError("held-out bearings must remain reserved and unselected")
    if any(value in parameters["bearings_deg"] or value in parameters["repeated_mirrored_bearings_deg"]
           for value in parameters["reserved_held_out_bearings_deg"]):
        raise ValueError("held-out bearings must not be selected in the calibration conditions")
    if _finite(parameters["duration_s"], "duration_s") != 1.0:
        raise ValueError("this calibration fixes each condition at 1.0 simulated second")
    if _finite(parameters["observation_interval_ms"], "observation_interval_ms") != OBSERVATION_INTERVAL_MS:
        raise ValueError("observation interval must match the production 20 ms runtime")
    if _finite(parameters["neural_step_ms"], "neural_step_ms") != NEURAL_STEP_MS:
        raise ValueError("neural step must match the production 5 ms runtime")
    if _finite(parameters["late_window_s"], "late_window_s") != 0.5:
        raise ValueError("late window is fixed at the final 0.5 simulated seconds")
    for name in ("background_luminance", "beacon_intensity"):
        if not 0.0 <= _finite(parameters[name], name) <= 1.0:
            raise ValueError(f"{name} must be within 0..1")
    if _finite(parameters["beacon_width"], "beacon_width") != 0.12:
        raise ValueError("beacon width must match the production default 0.12")
    if _finite(parameters["lamina_bias"], "lamina_bias") != 12.0:
        raise ValueError("lamina bias is fixed at the production 12.0 current")
    research = plan["research"]
    if not isinstance(research, dict) or not all(isinstance(research.get(key), str) and research[key]
                                                  for key in ("question", "hypothesis", "rationale", "claim_scope")):
        raise ValueError("research must state a nonempty question, hypothesis, rationale, and claim_scope")
    return plan


def input_hash(luminance: np.ndarray) -> str:
    values = np.ascontiguousarray(luminance, dtype=np.float32)
    digest = hashlib.sha256()
    digest.update(str(values.dtype).encode("ascii"))
    digest.update(str(tuple(values.shape)).encode("ascii"))
    digest.update(memoryview(values).cast("B"))
    return digest.hexdigest()


def condition_specs(parameters: dict[str, Any]) -> list[dict[str, Any]]:
    conditions = [
        {"name": "background", "kind": "background"},
        {"name": "annotation_left_population", "kind": "left"},
        {"name": "annotation_right_population", "kind": "right"},
    ]
    conditions.extend({"name": f"beacon_{bearing:+g}_deg", "kind": "beacon", "bearing_deg": bearing}
                      for bearing in parameters["bearings_deg"])
    conditions.extend({"name": f"beacon_{bearing:+g}_deg_repeat", "kind": "beacon_repeat", "bearing_deg": bearing}
                      for bearing in parameters["repeated_mirrored_bearings_deg"])
    if len(conditions) != 15:
        raise AssertionError("predeclared calibration must have 15 conditions")
    return conditions


def _encoder_for(uv: np.ndarray, left_positions: np.ndarray, right_positions: np.ndarray) -> NeuralRuntime:
    """Use production's private luminance encoder without starting its worker/service."""
    encoder = NeuralRuntime()
    # Do not widen the native coordinate storage: production _make_luminance
    # performs its arithmetic on NativeBrain.uv as supplied by the graph.
    coordinates = np.asarray(uv)
    encoder._brain = SimpleNamespace(uv=coordinates, retina=np.arange(len(coordinates), dtype=np.int32))
    encoder._left_positions = left_positions.astype(np.int32, copy=False)
    encoder._right_positions = right_positions.astype(np.int32, copy=False)
    encoder._body_state = None
    return encoder


def build_luminance(
    encoder: NeuralRuntime,
    *,
    kind: str,
    bearing_deg: float | None,
    parameters: dict[str, Any],
    heading_rad: float = 0.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    stimulus_kind = "beacon" if kind in {"beacon", "beacon_repeat"} else kind
    supplied: dict[str, float] = {
        "background": float(parameters["background_luminance"]),
        "intensity": float(parameters["beacon_intensity"]),
        "beacon_width": float(parameters["beacon_width"]),
    }
    if bearing_deg is not None:
        supplied["beacon_angle_rad"] = math.radians(float(bearing_deg))
    stimulus = validate_stimulus({"type": stimulus_kind, "parameters": supplied})
    encoder._stimulus = stimulus
    encoder._experiment = {
        "enabled": True, "feedback_mode": "fixed", "fixed_heading_rad": float(heading_rad),
        "motor_mode": "zero", "id": None, "observation_index": 0, "replay_length": 0,
    }
    values = np.ascontiguousarray(encoder._make_luminance(0.0), dtype=np.float32)
    if not np.isfinite(values).all() or np.any(values < 0.0) or np.any(values > 1.0):
        raise ValueError("production luminance encoder returned invalid values")
    return values, stimulus


def encoder_invariants(encoder: NeuralRuntime, parameters: dict[str, Any]) -> dict[str, Any]:
    """Check equivalence before running NativeBrain; no bearing is fitted here."""
    first, _ = build_luminance(encoder, kind="beacon", bearing_deg=0.0, parameters=parameters, heading_rad=0.0)
    shifted, _ = build_luminance(encoder, kind="beacon", bearing_deg=math.degrees(0.5), parameters=parameters, heading_rad=0.5)
    seam_negative, _ = build_luminance(encoder, kind="beacon", bearing_deg=-180.0, parameters=parameters, heading_rad=0.0)
    seam_positive, _ = build_luminance(encoder, kind="beacon", bearing_deg=180.0, parameters=parameters, heading_rad=0.0)
    rotation_equal = bool(np.array_equal(first, shifted))
    seam_equal = bool(np.array_equal(seam_negative, seam_positive))
    if not rotation_equal or not seam_equal:
        raise RuntimeError("production beacon encoder failed its rotational or ±pi seam equality invariant")
    return {
        "same_relative_cue_heading": {
            "first": {"cue_rad": 0.0, "heading_rad": 0.0, "sha256": input_hash(first)},
            "shifted": {"cue_rad": 0.5, "heading_rad": 0.5, "sha256": input_hash(shifted)},
            "vectors_exactly_equal": rotation_equal,
        },
        "pi_seam": {
            "negative_pi_sha256": input_hash(seam_negative),
            "positive_pi_sha256": input_hash(seam_positive),
            "vectors_exactly_equal": seam_equal,
        },
    }


def side_means(values: np.ndarray, sides: np.ndarray) -> dict[str, float]:
    result = {"all": float(np.mean(values, dtype=np.float64))}
    for side in ("L", "R"):
        selected = values[sides == side]
        if not selected.size:
            raise ValueError(f"retinal side {side} has no mapped receptors")
        result[side] = float(np.mean(selected, dtype=np.float64))
    return result


def aggregate_readouts(per_cell: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate without losing duplicate readout cells that share a type and side."""
    result: dict[str, dict[str, Any]] = {}
    for cell in per_cell:
        key = f"{cell['type']}:{cell['side']}"
        entry = result.setdefault(key, {"type": cell["type"], "side": cell["side"], "cells": 0,
                                        "spikes_interval_sum": 0, "rate_hz_ema_sum": 0.0})
        entry["cells"] += 1
        entry["spikes_interval_sum"] += int(cell["spikes_interval"])
        entry["rate_hz_ema_sum"] += float(cell["rate_hz_ema"])
    return result


def neural_observations_equal(first: list[dict[str, Any]], second: list[dict[str, Any]]) -> bool:
    """Compare deterministic neural/input records while excluding wall-clock measurements."""
    def stable(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
        copied = copy.deepcopy(observations)
        for observation in copied:
            observation.pop("kernel_wall_seconds", None)
            for step in observation.get("applied_input_steps", []):
                step.pop("kernel_wall_seconds", None)
        return copied
    return stable(first) == stable(second)


def _late_mean(observations: list[dict[str, Any]]) -> dict[str, Any]:
    if not observations:
        raise ValueError("cannot aggregate an empty late window")
    keys = ["spikes_interval", "active_neurons_interval"]
    activity = {key: float(np.mean([float(item[key]) for item in observations])) for key in keys}
    decoder = {
        "turn": float(np.mean([item["decoder"]["turn"] for item in observations])),
        "forward": float(np.mean([item["decoder"]["forward"] for item in observations])),
        "body_drive_left": float(np.mean([item["decoder"]["body_drive"][0] for item in observations])),
        "body_drive_right": float(np.mean([item["decoder"]["body_drive"][1] for item in observations])),
        "biological_role_turn": float(np.mean([item["decoder"]["biological_role_comparator"]["turn"] for item in observations])),
        "biological_role_forward": float(np.mean([item["decoder"]["biological_role_comparator"]["forward"] for item in observations])),
    }
    all_readout_keys = sorted({key for item in observations for key in item["readout_sums"]})
    readouts: dict[str, dict[str, Any]] = {}
    for key in all_readout_keys:
        present = [item["readout_sums"][key] for item in observations if key in item["readout_sums"]]
        readouts[key] = {
            "type": present[0]["type"], "side": present[0]["side"], "cells": present[0]["cells"],
            "rate_hz_ema_sum_mean": float(np.mean([item["rate_hz_ema_sum"] for item in present])),
            "spikes_interval_sum_mean": float(np.mean([item["spikes_interval_sum"] for item in present])),
        }
    receptor = {}
    for field in ("input_luminance_mean", "filtered_luminance_mean", "drive_mean"):
        receptor[field] = {side: float(np.mean([item["receptors"][field][side] for item in observations]))
                           for side in ("all", "L", "R")}
    return {"observations": len(observations), "activity_mean": activity, "decoder_mean": decoder,
            "readout_rate_sums_mean": readouts, "receptor_means": receptor}


def record_condition(
    *,
    spec: dict[str, Any],
    NativeBrain: Any,
    graph_path: Path,
    encoder: NeuralRuntime,
    parameters: dict[str, Any],
    sides: np.ndarray,
    readouts: list[dict[str, Any]],
) -> dict[str, Any]:
    brain = NativeBrain(str(graph_path))
    ids = np.asarray(brain.ids, dtype=np.int64)
    retina = _bounded_indexes(brain.retina, ids.size, "retina")
    if retina.size != sides.size:
        raise ValueError("source annotation sides are not aligned with NativeBrain.retina")
    luminance, stimulus = build_luminance(
        encoder, kind=spec["kind"], bearing_deg=spec.get("bearing_deg"), parameters=parameters,
    )
    if luminance.size != retina.size:
        raise ValueError("production encoder luminance does not align with NativeBrain.retina")
    initial_state = state_fingerprint(brain)
    decoder = FixedReadoutDecoder(copy.deepcopy(readouts))
    observation_count = int(round(float(parameters["duration_s"]) * 1000.0 / OBSERVATION_INTERVAL_MS))
    late_start = float(parameters["duration_s"]) - float(parameters["late_window_s"])
    observations: list[dict[str, Any]] = []
    condition_wall_start = time.perf_counter()
    for observation_index in range(observation_count):
        counts_total = np.zeros(ids.size, dtype=np.int32)
        applied_steps: list[dict[str, Any]] = []
        kernel_wall_total = 0.0
        for _ in range(STEPS_PER_OBSERVATION):
            start_s = float(brain.sim_ms) / 1000.0
            counts, kernel_wall = brain.step(luminance, NEURAL_STEP_MS, sugar=False, lamina_bias=float(parameters["lamina_bias"]))
            counts_array = np.asarray(counts, dtype=np.int32).reshape(-1)
            if counts_array.size != ids.size or np.any(counts_array < 0):
                raise RuntimeError("NativeBrain returned invalid per-neuron spike counts")
            if not math.isfinite(float(kernel_wall)) or float(kernel_wall) < 0:
                raise RuntimeError("NativeBrain returned invalid kernel timing")
            counts_total += counts_array
            kernel_wall_total += float(kernel_wall)
            filtered = np.asarray(brain.luminance, dtype=np.float64).reshape(-1)
            drive = np.asarray(brain.drive, dtype=np.float64).reshape(-1)[retina]
            if filtered.size != retina.size or drive.size != retina.size:
                raise RuntimeError("NativeBrain receptor state no longer aligns with retina")
            applied_steps.append({
                "start_sim_time_s": start_s,
                "end_sim_time_s": float(brain.sim_ms) / 1000.0,
                "retina_luminance_sha256": input_hash(luminance),
                "stimulus": stimulus,
                "receptors": {
                    "input_luminance_mean": side_means(luminance, sides),
                    "filtered_luminance_mean": side_means(filtered, sides),
                    "drive_mean": side_means(drive, sides),
                    "drive_definition": "NativeBrain.drive[retina] after its low-pass state update; native source computes 30*luminance/(0.02+luminance).",
                },
                "kernel_wall_seconds": float(kernel_wall),
            })
        end_s = float(brain.sim_ms) / 1000.0
        decoded = decoder.decode(counts_total, OBSERVATION_INTERVAL_MS / 1000.0)
        cells = [
            {"id": str(item["id"]), "index": int(item["index"]), "type": str(item["type"]), "side": str(item["side"]),
             "spikes_interval": int(item["spikes_interval"]), "rate_hz_ema": float(item["rate_hz_ema"])}
            for item in decoded["readouts"]
        ]
        observations.append({
            "observation_index": observation_index,
            "sim_time_s": end_s,
            "spikes_interval": int(counts_total.sum(dtype=np.int64)),
            "active_neurons_interval": int(np.count_nonzero(counts_total)),
            "applied_input_steps": applied_steps,
            "receptors": applied_steps[-1]["receptors"],
            "readouts_per_cell": cells,
            "readout_sums": aggregate_readouts(cells),
            "decoder": {
                "turn": float(decoded["turn"]), "forward": float(decoded["forward"]),
                "body_drive": [float(value) for value in decoded["body_drive"]],
                "bci_raw": {key: float(value) for key, value in decoded["bci_raw"].items()},
                "biological_role_comparator": {
                    "turn": float(decoded["biological_role_comparator"]["turn"]),
                    "forward": float(decoded["biological_role_comparator"]["forward"]),
                },
            },
            "kernel_wall_seconds": kernel_wall_total,
        })
    late = [item for item in observations if item["sim_time_s"] > late_start]
    return {
        "name": spec["name"], "kind": spec["kind"], "bearing_deg": spec.get("bearing_deg"),
        "reset": "fresh NativeBrain construction before this condition", "initial_state_selected_hashes": initial_state,
        "stimulus": stimulus,
        "input_luminance_sha256": input_hash(luminance),
        "input_luminance_summary": {"minimum": float(luminance.min()), "maximum": float(luminance.max()),
                                      "mean": float(luminance.mean(dtype=np.float64))},
        "timing": {"observations": observation_count, "observation_interval_ms": OBSERVATION_INTERVAL_MS,
                   "native_steps_per_observation": STEPS_PER_OBSERVATION, "native_step_ms": NEURAL_STEP_MS,
                   "simulated_s": float(brain.sim_ms) / 1000.0,
                   "outer_wall_seconds": time.perf_counter() - condition_wall_start},
        "late_window": {"start_exclusive_s": late_start, "end_inclusive_s": float(parameters["duration_s"]), **_late_mean(late)},
        "observations": observations,
    }


def _source_hashes(plan_path: Path, graph_path: Path, kernel_path: Path, model_manifest: Path) -> dict[str, Any]:
    source_native = PROJECT_ROOT / ".runtime" / "brain" / "source" / "doom" / "native.py"
    source_engine = PROJECT_ROOT / ".runtime" / "brain" / "source" / "doom" / "engine.py"
    files = {
        "plan": plan_path, "graph": graph_path, "kernel": kernel_path, "model_manifest": model_manifest,
        "runner": Path(__file__), "neural_runtime": PROJECT_ROOT / "flybrain" / "neural_runtime.py",
        "native_wrapper": source_native, "native_engine_reference": source_engine,
        "annotations": PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather",
    }
    return {name: {"path": str(path.resolve()), "sha256": file_sha256(path.resolve())} for name, path in files.items()}


def run(plan_path: Path, output_root: Path) -> Path:
    plan_path = plan_path.resolve()
    plan = load_plan(plan_path)
    parameters = plan["parameters"]
    source_root = PROJECT_ROOT / ".runtime" / "brain" / "source"
    graph_path = source_root / "outputs" / "doom" / "malecns_v1" / "graph.npz"
    kernel_path = source_root / "outputs" / "doom" / "libneural.dll"
    model_manifest_path = source_root / "outputs" / "doom" / "malecns_v1" / "manifest.json"
    for path in (source_root, graph_path, kernel_path, model_manifest_path):
        if not path.exists():
            raise FileNotFoundError(f"required pinned brain artifact is missing: {path}")
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = output_root / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir()
    submitted = plan_path.read_bytes()
    (run_dir / "submitted-plan.json").write_bytes(submitted)
    started = utc_now()
    provenance_before = _source_hashes(plan_path, graph_path, kernel_path, model_manifest_path)
    plan_sha256_before = hashlib.sha256(submitted).hexdigest()
    write_json(run_dir / "provenance-before.json", {"plan_sha256": plan_sha256_before,
                                                      "source_hashes": provenance_before})
    write_json(run_dir / "progress.json", {"status": "running", "started_at_utc": started, "conditions_completed": 0})
    NativeBrain = import_native_brain(source_root, kernel_path)
    reference_brain = NativeBrain(str(graph_path))
    ids = np.asarray(reference_brain.ids, dtype=np.int64)
    retina = _bounded_indexes(reference_brain.retina, ids.size, "retina")
    uv = np.asarray(reference_brain.uv)
    if uv.shape != (retina.size, 2) or not np.isfinite(uv).all():
        raise RuntimeError("NativeBrain.uv is not a finite retina-aligned coordinate array")
    annotations_path = PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather"
    sides = resolve_retina_sides(reference_brain, retina, None, annotations_path)
    if set(sides) != {"L", "R"}:
        raise RuntimeError(f"expected exact source rootSide labels L/R, found {sorted(set(sides))}")
    left_positions = np.flatnonzero(sides == "L").astype(np.int32)
    right_positions = np.flatnonzero(sides == "R").astype(np.int32)
    model = strict_json(model_manifest_path)
    readouts = model.get("readouts")
    if not isinstance(readouts, list) or not readouts:
        raise RuntimeError("model manifest has no selected readouts")
    encoder = _encoder_for(uv, left_positions, right_positions)
    invariants = encoder_invariants(encoder, parameters)
    source_sides = {
        "field": "rootSide", "values": ["L", "R"], "retina_mapped": int(retina.size),
        "left_receptors": int(left_positions.size), "right_receptors": int(right_positions.size),
        "left_root_ids": [int(value) for value in ids[retina[left_positions]]],
        "right_root_ids": [int(value) for value in ids[retina[right_positions]]],
    }
    write_json(run_dir / "retina-source-sides.json", source_sides)
    np.savez_compressed(run_dir / "inputs.npz", retina_graph_indices=retina, retina_root_ids=ids[retina],
                        retina_source_sides=sides, uv=uv)
    conditions: list[dict[str, Any]] = []
    try:
        for spec in condition_specs(parameters):
            condition = record_condition(spec=spec, NativeBrain=NativeBrain, graph_path=graph_path, encoder=encoder,
                                         parameters=parameters, sides=sides, readouts=readouts)
            conditions.append(condition)
            write_json(run_dir / "progress.json", {"status": "running", "started_at_utc": started,
                                                      "current_condition": spec["name"],
                                                      "conditions_completed": len(conditions),
                                                      "conditions_total": 15})
    except Exception as error:
        failed = {"schema": RUN_SCHEMA, "status": "failed", "started_at_utc": started,
                  "completed_at_utc": utc_now(), "error": str(error), "plan": plan,
                  "completed_conditions": conditions,
                  "provenance": {"before": provenance_before,
                                 "after": _source_hashes(plan_path, graph_path, kernel_path, model_manifest_path),
                                 "plan_sha256_before": plan_sha256_before,
                                 "plan_sha256_after": hashlib.sha256(plan_path.read_bytes()).hexdigest()}}
        write_json(run_dir / "run.json", failed)
        write_json(run_dir / "progress.json", {"status": "failed", "error": str(error), "conditions_completed": len(conditions)})
        raise
    repeat_pairs = []
    by_name = {condition["name"]: condition for condition in conditions}
    for bearing in EXPECTED_REPEAT_BEARINGS_DEG:
        base = by_name[f"beacon_{bearing:+g}_deg"]
        repeat = by_name[f"beacon_{bearing:+g}_deg_repeat"]
        repeat_pairs.append({
            "bearing_deg": bearing,
            "initial_state_hashes_equal": base["initial_state_selected_hashes"] == repeat["initial_state_selected_hashes"],
            "input_hash_equal": base["input_luminance_sha256"] == repeat["input_luminance_sha256"],
            "neural_input_records_exactly_equal": neural_observations_equal(base["observations"], repeat["observations"]),
            "comparison_excludes": ["kernel_wall_seconds", "outer_wall_seconds"],
        })
    reset_passed = all(item["initial_state_hashes_equal"] and item["input_hash_equal"] and item["neural_input_records_exactly_equal"]
                       for item in repeat_pairs)
    provenance_after = _source_hashes(plan_path, graph_path, kernel_path, model_manifest_path)
    plan_sha256_after = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    provenance_unchanged = provenance_before == provenance_after and plan_sha256_before == plan_sha256_after
    if not provenance_unchanged:
        raise RuntimeError("plan or source provenance changed during calibration; recorded results are not comparable")
    run_record = {
        "schema": RUN_SCHEMA, "status": "completed" if reset_passed else "repeatability_failed",
        "started_at_utc": started, "completed_at_utc": utc_now(), "plan": plan,
        "plan_sha256": plan_sha256_before, "conditions": conditions,
        "input_encoder_invariants": invariants,
        "repeatability": {"method": "fresh NativeBrain construction per condition", "pairs": repeat_pairs,
                            "passed": reset_passed},
        "source_annotation_sides": source_sides,
        "provenance": {"before": provenance_before, "after": provenance_after,
                       "plan_sha256_before": plan_sha256_before, "plan_sha256_after": plan_sha256_after,
                       "unchanged_during_run": provenance_unchanged},
        "assumptions": {
            "engine": "pinned DOOMFLY NativeBrain fixed dynamics", "learning": "off; no plasticity or training invoked",
            "body": "off; no FlyGym, body bridge, or body action call", "sensory": "production beacon encoder using inferred UV and default width 0.12; calibration only, not natural vision",
            "drive": "records actual NativeBrain.drive[retina] after each 5 ms low-pass update and native saturating transform",
            "decoder": "production FixedReadoutDecoder; body drives are reported but not applied",
        },
        "raw_data": {"retina_source_sides_file": "retina-source-sides.json", "inputs_file": "inputs.npz",
                     "inputs_sha256": file_sha256(run_dir / "inputs.npz")},
    }
    write_json(run_dir / "run.json", run_record)
    write_json(run_dir / "progress.json", {"status": run_record["status"], "completed_at_utc": run_record["completed_at_utc"],
                                              "conditions_completed": len(conditions)})
    return run_dir


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=PROJECT_ROOT / "benchmarks" / "neural-calibration.json")
    parser.add_argument("--output-root", type=Path, default=PROJECT_ROOT / "outputs" / "neural-calibration")
    return parser


def main() -> int:
    args = parser().parse_args()
    try:
        run_dir = run(args.plan, args.output_root)
    except Exception as error:
        print(f"neural directional calibration failed: {error}", file=sys.stderr)
        return 1
    print(f"recorded neural directional calibration: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
