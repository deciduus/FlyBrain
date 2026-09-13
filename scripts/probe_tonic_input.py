"""Run the predeclared whole-graph tonic-lamina intervention matrix.

Every condition constructs a fresh pinned NativeBrain. Decoder values are
observations only: this script neither starts nor calls the body or neural HTTP
services, applies no learning rule, and does not select a preferred bias.
"""

from __future__ import annotations

import argparse
import copy
from datetime import UTC, datetime
import gc
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Iterable
import uuid

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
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
    NEURAL_STEP_MS,
    OBSERVATION_INTERVAL_MS,
    STEPS_PER_OBSERVATION,
    validate_stimulus,
)
from scripts.calibrate_neural_direction import (  # noqa: E402
    _encoder_for,
    aggregate_readouts,
    input_hash,
    side_means,
    strict_json,
)


PLAN_SCHEMA = "flybrain.tonic_input.plan.v1"
RUN_SCHEMA = "flybrain.tonic_input.run.v1"
DEFAULT_PLAN = PROJECT_ROOT / "benchmarks" / "tonic-input.json"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "tonic-input"
EXPECTED_BIASES = [0.0, 6.0, 12.0]
EXPECTED_REPEAT_BIASES = [0.0, 12.0]
EXPECTED_STIMULI = [
    {"id": "dark", "type": "dark_retina"},
    {"id": "annotation_left", "type": "annotation_left"},
    {"id": "annotation_right", "type": "annotation_right"},
    {"id": "bilateral", "type": "bilateral_retina"},
    {"id": "world_beacon_neg90", "type": "world_beacon", "bearing_deg": -90.0},
    {"id": "world_beacon_pos90", "type": "world_beacon", "bearing_deg": 90.0},
]
EXPECTED_REPEATS = ["dark", "annotation_left", "annotation_right"]


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def _numeric_list(value: Any, name: str) -> list[float]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    return [_finite(item, f"{name}[{index}]") for index, item in enumerate(value)]


def load_plan(path: Path) -> dict[str, Any]:
    plan = strict_json(path)
    if set(plan) != {"schema", "name", "parameters", "research"}:
        raise ValueError("plan must contain exactly schema, name, parameters, and research")
    if plan["schema"] != PLAN_SCHEMA or plan["name"] != "tonic-input-v1":
        raise ValueError("unexpected tonic-input plan schema or name")
    parameters = plan["parameters"]
    required = {
        "duration_s", "late_window_s", "observation_interval_ms", "neural_step_ms",
        "lamina_biases", "background_luminance", "retina_intensity", "beacon_width",
        "base_stimuli", "repeat_stimulus_ids", "repeat_biases",
    }
    if not isinstance(parameters, dict) or set(parameters) != required:
        raise ValueError(f"plan parameters must contain exactly {sorted(required)}")
    if _finite(parameters["duration_s"], "duration_s") != 1.0:
        raise ValueError("each condition is fixed at one simulated second")
    if _finite(parameters["late_window_s"], "late_window_s") != 0.5:
        raise ValueError("late window is fixed at the final 0.5 seconds")
    if _finite(parameters["observation_interval_ms"], "observation_interval_ms") != OBSERVATION_INTERVAL_MS:
        raise ValueError("observation interval must remain 20 ms")
    if _finite(parameters["neural_step_ms"], "neural_step_ms") != NEURAL_STEP_MS:
        raise ValueError("native neural input interval must remain 5 ms")
    if _numeric_list(parameters["lamina_biases"], "lamina_biases") != EXPECTED_BIASES:
        raise ValueError("lamina biases must remain predeclared as 0, 6, and 12")
    if _numeric_list(parameters["repeat_biases"], "repeat_biases") != EXPECTED_REPEAT_BIASES:
        raise ValueError("repeat biases must remain predeclared as 0 and 12")
    for key, expected in (("background_luminance", 0.0), ("retina_intensity", 1.0), ("beacon_width", 0.12)):
        if _finite(parameters[key], key) != expected:
            raise ValueError(f"{key} must remain fixed at {expected}")
    stimuli = parameters["base_stimuli"]
    if not isinstance(stimuli, list) or len(stimuli) != len(EXPECTED_STIMULI):
        raise ValueError("base_stimuli must contain the six predeclared conditions")
    for index, (actual, expected) in enumerate(zip(stimuli, EXPECTED_STIMULI, strict=True)):
        if not isinstance(actual, dict) or set(actual) != set(expected):
            raise ValueError(f"base_stimuli[{index}] has an invalid shape")
        if actual.get("id") != expected["id"] or actual.get("type") != expected["type"]:
            raise ValueError(f"base_stimuli[{index}] differs from the predeclared stimulus")
        if "bearing_deg" in expected and _finite(actual["bearing_deg"], "bearing_deg") != expected["bearing_deg"]:
            raise ValueError(f"base_stimuli[{index}] bearing differs from the predeclared value")
    if parameters["repeat_stimulus_ids"] != EXPECTED_REPEATS:
        raise ValueError("repeat stimuli must remain dark, annotation_left, and annotation_right")
    research = plan["research"]
    required_research = {"question", "design", "comparison_boundary", "decision_boundary", "claim_scope"}
    if not isinstance(research, dict) or set(research) != required_research:
        raise ValueError(f"research must contain exactly {sorted(required_research)}")
    if not all(isinstance(research[key], str) and research[key] for key in required_research):
        raise ValueError("research fields must be nonempty strings")
    if len(condition_specs(plan)) != 24:
        raise AssertionError("tonic-input plan must resolve to exactly 24 conditions")
    return plan


def _bias_label(value: float) -> str:
    return f"{value:g}".replace("-", "neg").replace(".", "p")


def condition_specs(plan: dict[str, Any]) -> list[dict[str, Any]]:
    parameters = plan["parameters"]
    specs: list[dict[str, Any]] = []
    for bias in parameters["lamina_biases"]:
        for stimulus in parameters["base_stimuli"]:
            specs.append({
                "name": f"bias_{_bias_label(float(bias))}_{stimulus['id']}",
                "lamina_bias": float(bias),
                "stimulus": copy.deepcopy(stimulus),
                "repeat_of": None,
            })
    by_id = {item["id"]: item for item in parameters["base_stimuli"]}
    for bias in parameters["repeat_biases"]:
        for stimulus_id in parameters["repeat_stimulus_ids"]:
            specs.append({
                "name": f"bias_{_bias_label(float(bias))}_{stimulus_id}_repeat",
                "lamina_bias": float(bias),
                "stimulus": copy.deepcopy(by_id[stimulus_id]),
                "repeat_of": f"bias_{_bias_label(float(bias))}_{stimulus_id}",
            })
    return specs


def build_luminance(
    encoder: Any,
    stimulus: dict[str, Any],
    parameters: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any]]:
    background = float(parameters["background_luminance"])
    intensity = float(parameters["retina_intensity"])
    kind = stimulus["type"]
    if kind == "dark_retina":
        values = np.full(len(encoder._brain.retina), background, dtype=np.float32)
        record = {"type": kind, "parameters": {"background": background, "intensity": 0.0}}
    elif kind == "bilateral_retina":
        values = np.full(len(encoder._brain.retina), intensity, dtype=np.float32)
        record = {"type": kind, "parameters": {"background": background, "intensity": intensity}}
    else:
        runtime_kind = {"annotation_left": "left", "annotation_right": "right"}.get(kind, kind)
        supplied: dict[str, float] = {"background": background, "intensity": intensity}
        if runtime_kind == "world_beacon":
            supplied.update(
                beacon_width=float(parameters["beacon_width"]),
                beacon_angle_rad=math.radians(float(stimulus["bearing_deg"])),
            )
        validated = validate_stimulus({"type": runtime_kind, "parameters": supplied})
        encoder._stimulus = validated
        encoder._experiment = {
            "enabled": True,
            "feedback_mode": "fixed",
            "fixed_heading_rad": 0.0,
            "motor_mode": "zero",
            "id": None,
            "observation_index": 0,
            "replay_length": 0,
        }
        values = encoder._make_luminance(0.0)
        record = {
            "type": kind,
            "production_runtime_type": runtime_kind,
            "parameters": {
                "background": background,
                "intensity": intensity,
                **({"beacon_width": float(parameters["beacon_width"]),
                    "bearing_deg": float(stimulus["bearing_deg"]),
                    "fixed_heading_rad": 0.0} if runtime_kind == "world_beacon" else {}),
            },
        }
    values = np.ascontiguousarray(values, dtype=np.float32)
    if values.ndim != 1 or values.size != len(encoder._brain.retina):
        raise RuntimeError("retinal input is not aligned with NativeBrain.retina")
    if not np.isfinite(values).all() or np.any(values < 0.0) or np.any(values > 1.0):
        raise RuntimeError("retinal input is outside finite 0..1 bounds")
    return values, record


def _stats(values: np.ndarray) -> dict[str, Any]:
    array = np.asarray(values, dtype=np.float64).reshape(-1)
    if not array.size:
        return {"count": 0, "minimum": None, "maximum": None, "mean": None, "sum": 0.0, "nonzero": 0}
    return {
        "count": int(array.size),
        "minimum": float(array.min()),
        "maximum": float(array.max()),
        "mean": float(array.mean()),
        "sum": float(array.sum()),
        "nonzero": int(np.count_nonzero(array)),
    }


def drive_group_summary(
    drive: np.ndarray,
    retina: np.ndarray,
    lamina: np.ndarray,
    overlap: np.ndarray,
) -> dict[str, Any]:
    drive = np.asarray(drive)
    retina = np.asarray(retina, dtype=np.int64)
    lamina = np.asarray(lamina, dtype=np.int64)
    overlap = np.asarray(overlap, dtype=np.int64)
    retina_only = retina[~np.isin(retina, overlap)]
    lamina_only = lamina[~np.isin(lamina, overlap)]
    return {
        "retina_all": _stats(drive[retina]),
        "lamina_all": _stats(drive[lamina]),
        "retina_lamina_overlap": _stats(drive[overlap]),
        "retina_only": _stats(drive[retina_only]),
        "lamina_only": _stats(drive[lamina_only]),
        "assignment_order": "lamina bias is assigned first; retinal drive then overwrites any overlap nodes",
    }


def _stable_observations(observations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stable = copy.deepcopy(observations)
    for observation in stable:
        observation.pop("kernel_wall_seconds", None)
        for step in observation["applied_input_steps"]:
            step.pop("kernel_wall_seconds", None)
    return stable


def neural_repeat_equal(first: dict[str, Any], repeat: dict[str, Any]) -> bool:
    return (
        first["initial_state_selected_hashes"] == repeat["initial_state_selected_hashes"]
        and first["input_luminance_sha256"] == repeat["input_luminance_sha256"]
        and first["per_cell_counts"]["total_counts_sha256"] == repeat["per_cell_counts"]["total_counts_sha256"]
        and first["per_cell_counts"]["late_counts_sha256"] == repeat["per_cell_counts"]["late_counts_sha256"]
        and _stable_observations(first["observations"]) == _stable_observations(repeat["observations"])
    )


def _late_summary(observations: list[dict[str, Any]]) -> dict[str, Any]:
    if not observations:
        raise RuntimeError("late window is empty")
    readout_keys = sorted({key for item in observations for key in item["readout_sums"]})
    return {
        "observations": len(observations),
        "spikes_interval_mean": float(np.mean([item["spikes_interval"] for item in observations])),
        "active_neurons_interval_mean": float(np.mean([item["active_neurons_interval"] for item in observations])),
        "decoder_mean": {
            key: float(np.mean([item["decoder"][key] for item in observations]))
            for key in ("bci_forward", "bci_turn", "adapter_forward", "adapter_turn",
                        "comparator_forward", "comparator_turn")
        },
        "readouts": {
            key: {
                "cells": observations[0]["readout_sums"][key]["cells"],
                "spikes_interval_sum_mean": float(np.mean([
                    item["readout_sums"][key]["spikes_interval_sum"] for item in observations
                ])),
                "rate_hz_ema_sum_mean": float(np.mean([
                    item["readout_sums"][key]["rate_hz_ema_sum"] for item in observations
                ])),
            }
            for key in readout_keys
        },
    }


def _write_json_new(path: Path, value: Any) -> None:
    def ready(item: Any) -> Any:
        if isinstance(item, np.generic):
            return item.item()
        if isinstance(item, np.ndarray):
            return item.tolist()
        if isinstance(item, Path):
            return str(item)
        if isinstance(item, dict):
            return {str(key): ready(child) for key, child in item.items()}
        if isinstance(item, (list, tuple)):
            return [ready(child) for child in item]
        return item
    with path.open("x", encoding="utf-8") as stream:
        json.dump(ready(value), stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def _save_counts_new(path: Path, graph_ids: np.ndarray, total: np.ndarray, late: np.ndarray) -> None:
    if path.exists():
        raise FileExistsError(path)
    with path.open("xb") as stream:
        np.savez_compressed(
            stream,
            graph_index=np.arange(graph_ids.size, dtype=np.uint32),
            graph_root_id=np.asarray(graph_ids, dtype=np.int64),
            total_spike_counts=np.asarray(total, dtype=np.int64),
            late_window_spike_counts=np.asarray(late, dtype=np.int64),
        )


def _source_hashes(plan_path: Path, graph_path: Path, kernel_path: Path, model_manifest: Path) -> dict[str, Any]:
    files = {
        "plan": plan_path,
        "runner": Path(__file__),
        "graph": graph_path,
        "kernel": kernel_path,
        "model_manifest": model_manifest,
        "neural_runtime": PROJECT_ROOT / "flybrain" / "neural_runtime.py",
        "native_wrapper": PROJECT_ROOT / ".runtime" / "brain" / "source" / "doom" / "native.py",
        "native_engine_reference": PROJECT_ROOT / ".runtime" / "brain" / "source" / "doom" / "engine.py",
        "annotations": PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather",
    }
    return {
        key: {"path": str(path.resolve()), "sha256": file_sha256(path.resolve())}
        for key, path in files.items()
    }


def record_condition(
    *,
    spec: dict[str, Any],
    NativeBrain: Any,
    graph_path: Path,
    encoder: Any,
    parameters: dict[str, Any],
    sides: np.ndarray,
    reference_ids: np.ndarray,
    reference_retina: np.ndarray,
    reference_lamina: np.ndarray,
    overlap: np.ndarray,
    readouts: list[dict[str, Any]],
    counts_path: Path,
) -> dict[str, Any]:
    brain = NativeBrain(str(graph_path))
    ids = np.asarray(brain.ids, dtype=np.int64)
    retina = _bounded_indexes(brain.retina, ids.size, "retina")
    lamina = _bounded_indexes(brain.lamina, ids.size, "lamina")
    if not np.array_equal(ids, reference_ids) or not np.array_equal(retina, reference_retina) or not np.array_equal(lamina, reference_lamina):
        raise RuntimeError("fresh NativeBrain graph mapping differs from the reference graph")
    luminance, stimulus_record = build_luminance(encoder, spec["stimulus"], parameters)
    initial_state = state_fingerprint(brain)
    decoder = FixedReadoutDecoder(copy.deepcopy(readouts))
    observation_count = int(round(parameters["duration_s"] * 1000.0 / OBSERVATION_INTERVAL_MS))
    late_start = parameters["duration_s"] - parameters["late_window_s"]
    total_counts = np.zeros(ids.size, dtype=np.int64)
    late_counts = np.zeros(ids.size, dtype=np.int64)
    observations: list[dict[str, Any]] = []
    rss_samples: list[float] = []
    process_cpu_start = time.process_time()
    wall_start = time.perf_counter()
    try:
        import psutil
        process = psutil.Process()
    except ImportError:
        process = None
    for observation_index in range(observation_count):
        counts_interval = np.zeros(ids.size, dtype=np.int32)
        applied_steps: list[dict[str, Any]] = []
        kernel_wall_total = 0.0
        for input_index in range(STEPS_PER_OBSERVATION):
            start_s = float(brain.sim_ms) / 1000.0
            counts, kernel_wall = brain.step(
                luminance,
                NEURAL_STEP_MS,
                sugar=False,
                lamina_bias=float(spec["lamina_bias"]),
            )
            counts_array = np.asarray(counts, dtype=np.int32).reshape(-1)
            if counts_array.size != ids.size or np.any(counts_array < 0):
                raise RuntimeError("NativeBrain returned invalid per-cell counts")
            counts_interval += counts_array
            kernel_wall_total += float(kernel_wall)
            filtered = np.asarray(brain.luminance).reshape(-1)
            actual_drive = np.asarray(brain.drive).reshape(-1)
            if filtered.size != retina.size or actual_drive.size != ids.size:
                raise RuntimeError("NativeBrain receptor or drive state changed shape")
            expected_retina_drive = 30.0 * filtered / (0.02 + filtered)
            if not np.allclose(actual_drive[retina], expected_retina_drive, rtol=1e-6, atol=1e-6):
                raise RuntimeError("actual retinal drive differs from the reviewed NativeBrain equation")
            lamina_only = lamina[~np.isin(lamina, overlap)]
            if lamina_only.size and not np.all(actual_drive[lamina_only] == np.float32(spec["lamina_bias"])):
                raise RuntimeError("actual lamina-only drive differs from the requested tonic bias")
            applied_steps.append({
                "input_index": input_index,
                "start_sim_time_s": start_s,
                "end_sim_time_s": float(brain.sim_ms) / 1000.0,
                "retina_luminance_sha256": input_hash(luminance),
                "retina_luminance_dtype": str(luminance.dtype),
                "receptors": {
                    "input_luminance_mean": side_means(luminance, sides),
                    "filtered_luminance_mean": side_means(filtered, sides),
                },
                "actual_drive": drive_group_summary(actual_drive, retina, lamina, overlap),
                "lamina_bias_requested_model_units": float(spec["lamina_bias"]),
                "kernel_wall_seconds": float(kernel_wall),
            })
        end_s = float(brain.sim_ms) / 1000.0
        expected_end_s = (observation_index + 1) * OBSERVATION_INTERVAL_MS / 1000.0
        if not math.isclose(end_s, expected_end_s, rel_tol=0.0, abs_tol=1e-9):
            raise RuntimeError("NativeBrain time did not advance by exact 4x5 ms observations")
        total_counts += counts_interval
        if end_s > late_start:
            late_counts += counts_interval
        decoded = decoder.decode(counts_interval, OBSERVATION_INTERVAL_MS / 1000.0)
        cells = [
            {
                "id": str(item["id"]),
                "index": int(item["index"]),
                "type": str(item["type"]),
                "side": str(item["side"]),
                "spikes_interval": int(item["spikes_interval"]),
                "rate_hz_ema": float(item["rate_hz_ema"]),
            }
            for item in decoded["readouts"]
        ]
        observation = {
            "observation_index": observation_index,
            "sim_time_s": end_s,
            "spikes_interval": int(counts_interval.sum(dtype=np.int64)),
            "active_neurons_interval": int(np.count_nonzero(counts_interval)),
            "per_cell_interval_counts_sha256": array_sha256(counts_interval),
            "applied_input_steps": applied_steps,
            "readouts_per_cell": cells,
            "readout_sums": aggregate_readouts(cells),
            "decoder": {
                "bci_forward": float(decoded["bci_raw"]["forward_0_to_20"]),
                "bci_turn": float(decoded["bci_raw"]["turn_minus6_to6"]),
                "adapter_forward": float(decoded["forward"]),
                "adapter_turn": float(decoded["turn"]),
                "body_drive_unapplied": [float(value) for value in decoded["body_drive"]],
                "comparator_forward": float(decoded["biological_role_comparator"]["forward"]),
                "comparator_turn": float(decoded["biological_role_comparator"]["turn"]),
            },
            "kernel_wall_seconds": kernel_wall_total,
        }
        observations.append(observation)
        if process is not None:
            rss_samples.append(process.memory_info().rss / 1048576.0)
    if int(total_counts.sum()) != sum(item["spikes_interval"] for item in observations):
        raise RuntimeError("complete per-cell totals do not conserve trace spike totals")
    late_observations = [item for item in observations if item["sim_time_s"] > late_start]
    if int(late_counts.sum()) != sum(item["spikes_interval"] for item in late_observations):
        raise RuntimeError("complete per-cell late counts do not conserve late trace totals")
    _save_counts_new(counts_path, ids, total_counts, late_counts)
    result = {
        "name": spec["name"],
        "lamina_bias_model_units": float(spec["lamina_bias"]),
        "stimulus_id": spec["stimulus"]["id"],
        "stimulus": stimulus_record,
        "repeat_of": spec["repeat_of"],
        "reset": "fresh NativeBrain construction before this condition",
        "initial_state_selected_hashes": initial_state,
        "input_luminance_sha256": input_hash(luminance),
        "input_luminance_summary": _stats(luminance),
        "timing": {
            "observations": observation_count,
            "observation_interval_ms": OBSERVATION_INTERVAL_MS,
            "native_steps_per_observation": STEPS_PER_OBSERVATION,
            "native_step_ms": NEURAL_STEP_MS,
            "simulated_s": float(brain.sim_ms) / 1000.0,
            "kernel_wall_seconds_sum": float(sum(item["kernel_wall_seconds"] for item in observations)),
            "outer_wall_seconds": time.perf_counter() - wall_start,
            "process_cpu_seconds": time.process_time() - process_cpu_start,
        },
        "resource_approximate": {
            "rss_mib_min": min(rss_samples) if rss_samples else None,
            "rss_mib_max": max(rss_samples) if rss_samples else None,
        },
        "late_window": {
            "start_exclusive_s": late_start,
            "end_inclusive_s": parameters["duration_s"],
            **_late_summary(late_observations),
        },
        "per_cell_counts": {
            "path": counts_path.name,
            "cells": int(ids.size),
            "total_counts_sha256": array_sha256(total_counts),
            "late_counts_sha256": array_sha256(late_counts),
            "file_sha256": file_sha256(counts_path),
            "total_spikes": int(total_counts.sum()),
            "late_window_spikes": int(late_counts.sum()),
        },
        "observations": observations,
        "body_applied": False,
        "learning_active": False,
    }
    del brain
    gc.collect()
    return result


def cross_bias_input_gates(conditions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    gates: list[dict[str, Any]] = []
    for stimulus in EXPECTED_STIMULI:
        selected = [
            item for item in conditions
            if item["stimulus_id"] == stimulus["id"] and item["repeat_of"] is None
        ]
        hashes = {item["input_luminance_sha256"] for item in selected}
        gate = {
            "stimulus_id": stimulus["id"],
            "conditions": [item["name"] for item in selected],
            "input_hashes": sorted(hashes),
            "same_input_hash_at_bias_0_6_12": len(selected) == 3 and len(hashes) == 1,
        }
        gates.append(gate)
    return gates


def run(plan_path: Path, output_root: Path) -> Path:
    plan_path = plan_path.resolve()
    plan = load_plan(plan_path)
    parameters = plan["parameters"]
    source_root = PROJECT_ROOT / ".runtime" / "brain" / "source"
    graph_path = source_root / "outputs" / "doom" / "malecns_v1" / "graph.npz"
    kernel_path = source_root / "outputs" / "doom" / "libneural.dll"
    model_manifest_path = source_root / "outputs" / "doom" / "malecns_v1" / "manifest.json"
    annotations_path = PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather"
    for path in (source_root, graph_path, kernel_path, model_manifest_path, annotations_path):
        if not path.exists():
            raise FileNotFoundError(f"required pinned brain artifact is missing: {path}")
    output_root = output_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = output_root / f"{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}-{uuid.uuid4().hex[:8]}"
    run_dir.mkdir()
    counts_dir = run_dir / "per-cell-counts"
    traces_dir = run_dir / "raw-traces"
    counts_dir.mkdir()
    traces_dir.mkdir()
    submitted = plan_path.read_bytes()
    (run_dir / "submitted-plan.json").write_bytes(submitted)
    before = _source_hashes(plan_path, graph_path, kernel_path, model_manifest_path)
    _write_json_new(run_dir / "provenance-before.json", {"captured_utc": utc_now(), "source_hashes": before})
    NativeBrain = import_native_brain(source_root, kernel_path)
    reference = NativeBrain(str(graph_path))
    ids = np.asarray(reference.ids, dtype=np.int64).copy()
    retina = _bounded_indexes(reference.retina, ids.size, "retina").astype(np.int32)
    lamina = _bounded_indexes(reference.lamina, ids.size, "lamina").astype(np.int32)
    uv = np.asarray(reference.uv)
    if uv.shape != (retina.size, 2) or not np.isfinite(uv).all():
        raise RuntimeError("NativeBrain.uv is not a finite retina-aligned array")
    native_uv_dtype = str(uv.dtype)
    sides = resolve_retina_sides(reference, retina, None, annotations_path)
    if set(sides) != {"L", "R"}:
        raise RuntimeError(f"expected exact rootSide L/R labels, found {sorted(set(sides))}")
    left_positions = np.flatnonzero(sides == "L").astype(np.int32)
    right_positions = np.flatnonzero(sides == "R").astype(np.int32)
    overlap = np.intersect1d(retina, lamina, assume_unique=True).astype(np.int32)
    encoder = _encoder_for(uv, left_positions, right_positions)
    if str(np.asarray(encoder._brain.uv).dtype) != native_uv_dtype:
        raise RuntimeError("production encoder widened or changed the native UV dtype")
    model = strict_json(model_manifest_path)
    if int(model.get("neurons", -1)) != ids.size or not isinstance(model.get("readouts"), list):
        raise RuntimeError("model manifest does not match the complete retained graph")
    input_arrays: dict[str, np.ndarray] = {}
    input_records: dict[str, Any] = {}
    for stimulus in parameters["base_stimuli"]:
        values, record = build_luminance(encoder, stimulus, parameters)
        input_arrays[f"luminance_{stimulus['id']}"] = values
        input_records[stimulus["id"]] = {
            "stimulus": record,
            "sha256": input_hash(values),
            "dtype": str(values.dtype),
            "count": int(values.size),
            "summary": _stats(values),
        }
    inputs_path = run_dir / "inputs.npz"
    with inputs_path.open("xb") as stream:
        np.savez_compressed(
            stream,
            graph_root_ids=ids,
            retina_graph_indices=retina,
            lamina_graph_indices=lamina,
            retina_lamina_overlap_graph_indices=overlap,
            retina_root_sides=sides,
            uv=uv,
            **input_arrays,
        )
    input_manifest = {
        "file": inputs_path.name,
        "file_sha256": file_sha256(inputs_path),
        "native_uv_dtype_preserved": native_uv_dtype,
        "retina_count": int(retina.size),
        "lamina_count": int(lamina.size),
        "retina_lamina_overlap_count": int(overlap.size),
        "retina_only_count": int(retina.size - overlap.size),
        "lamina_only_count": int(lamina.size - overlap.size),
        "overlap_assignment": "NativeBrain assigns lamina bias first, then retinal drive overwrites overlap nodes",
        "stimuli": input_records,
    }
    _write_json_new(run_dir / "input-manifest.json", input_manifest)
    del reference
    gc.collect()
    conditions: list[dict[str, Any]] = []
    try:
        for index, spec in enumerate(condition_specs(plan), start=1):
            counts_path = counts_dir / f"{index:02d}-{spec['name']}.npz"
            condition = record_condition(
                spec=spec,
                NativeBrain=NativeBrain,
                graph_path=graph_path,
                encoder=encoder,
                parameters=parameters,
                sides=sides,
                reference_ids=ids,
                reference_retina=retina,
                reference_lamina=lamina,
                overlap=overlap,
                readouts=model["readouts"],
                counts_path=counts_path,
            )
            trace_path = traces_dir / f"{index:02d}-{spec['name']}.json"
            condition["per_cell_counts"]["path"] = str(counts_path.relative_to(run_dir)).replace("\\", "/")
            _write_json_new(trace_path, condition)
            condition["raw_trace"] = {
                "path": str(trace_path.relative_to(run_dir)).replace("\\", "/"),
                "sha256": file_sha256(trace_path),
            }
            conditions.append(condition)
    except Exception as error:
        _write_json_new(run_dir / "failure.json", {
            "schema": RUN_SCHEMA,
            "status": "failed",
            "completed_utc": utc_now(),
            "error": f"{type(error).__name__}: {error}",
            "completed_conditions": [{"name": item["name"], "raw_trace": item["raw_trace"]} for item in conditions],
        })
        raise
    by_name = {item["name"]: item for item in conditions}
    repeat_gates = []
    for item in conditions:
        if item["repeat_of"] is None:
            continue
        base = by_name[item["repeat_of"]]
        repeat_gates.append({
            "base": base["name"],
            "repeat": item["name"],
            "input_hash_equal": base["input_luminance_sha256"] == item["input_luminance_sha256"],
            "initial_state_hashes_equal": base["initial_state_selected_hashes"] == item["initial_state_selected_hashes"],
            "exact_neural_records_equal_excluding_wall_times": neural_repeat_equal(base, item),
        })
    cross_bias_gates = cross_bias_input_gates(conditions)
    repeat_passed = len(repeat_gates) == 6 and all(
        gate["input_hash_equal"] and gate["initial_state_hashes_equal"]
        and gate["exact_neural_records_equal_excluding_wall_times"] for gate in repeat_gates
    )
    cross_bias_passed = len(cross_bias_gates) == 6 and all(
        gate["same_input_hash_at_bias_0_6_12"] for gate in cross_bias_gates
    )
    after = _source_hashes(plan_path, graph_path, kernel_path, model_manifest_path)
    sources_stable = before == after
    if not sources_stable or not repeat_passed or not cross_bias_passed:
        raise RuntimeError("tonic-input technical repeat, input, or provenance gate failed")
    condition_index = [
        {
            "name": item["name"],
            "lamina_bias_model_units": item["lamina_bias_model_units"],
            "stimulus_id": item["stimulus_id"],
            "repeat_of": item["repeat_of"],
            "input_luminance_sha256": item["input_luminance_sha256"],
            "late_window": item["late_window"],
            "timing": item["timing"],
            "resource_approximate": item["resource_approximate"],
            "per_cell_counts": item["per_cell_counts"],
            "raw_trace": item["raw_trace"],
        }
        for item in conditions
    ]
    run_record = {
        "schema": RUN_SCHEMA,
        "status": "completed",
        "completed_utc": utc_now(),
        "plan": plan,
        "graph": {
            "neurons": int(ids.size),
            "all_nodes_retained": True,
            "body_applied": False,
            "learning_active": False,
        },
        "input_manifest": "input-manifest.json",
        "conditions": condition_index,
        "repeatability": {"passed": repeat_passed, "pairs": repeat_gates},
        "same_input_cross_bias": {"passed": cross_bias_passed, "groups": cross_bias_gates},
        "provenance": {"before": before, "after": after, "unchanged_during_run": sources_stable},
        "claim_boundary": "Fixed whole-graph neural intervention only; no body action, fitting, learning, default selection, or acquired competence claim.",
    }
    run_path = run_dir / "run.json"
    _write_json_new(run_path, run_record)
    evidence_files = sorted(
        path for path in run_dir.rglob("*")
        if path.is_file() and path.name != "evidence-manifest.json"
    )
    _write_json_new(run_dir / "evidence-manifest.json", {
        "schema": "flybrain.tonic_input.evidence.v1",
        "run_record": {"path": run_path.name, "sha256": file_sha256(run_path)},
        "files": [
            {
                "path": str(path.relative_to(run_dir)).replace("\\", "/"),
                "bytes": path.stat().st_size,
                "sha256": file_sha256(path),
            }
            for path in evidence_files
        ],
        "content_addressed_after_completion": True,
    })
    return run_dir


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    value.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    value.add_argument("--validate-only", action="store_true")
    return value


def main(argv: Iterable[str] | None = None) -> int:
    args = parser().parse_args(list(argv) if argv is not None else None)
    try:
        plan = load_plan(args.plan.resolve())
        if args.validate_only:
            print(json.dumps({
                "status": "valid",
                "conditions": len(condition_specs(plan)),
                "biases": plan["parameters"]["lamina_biases"],
                "base_conditions": 18,
                "repeat_conditions": 6,
                "runtime_started": False,
            }, indent=2))
            return 0
        run_dir = run(args.plan, args.output_root)
    except Exception as error:
        print(f"tonic-input probe failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
