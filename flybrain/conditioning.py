"""Explicit experimental stimulation and local plasticity for NativeBrain.

``step_with_current`` is adapted from DOOMFLY's ``doom/native.py`` wrapper,
which is distributed under the MIT License:

Copyright (c) 2026 nftechie and DOOMFLY contributors

Full upstream license text:
https://github.com/nftechie/doomfly/blob/71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33/LICENSE

The plasticity rule in this module is a declared FlyBrain experiment.  It is
not part of DOOMFLY, and it does not claim calibrated dopamine dynamics.
"""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import time
from typing import Any
import uuid

import numpy as np


SCHEMA = "flybrain.candidate_eligibility_plasticity"
VERSION = 1
ELIGIBILITY_TAU_MS = 500.0
ETA_MIN = 1e-12
ETA_MAX = 1.0
MINIMUM_FRACTION_MIN = 0.1
MINIMUM_FRACTION_MAX = 1.0
MAX_STEP_DURATION_MS = 10_000.0

MODEL_PARAMETERS = {
    "eligibility_tau_ms": ELIGIBILITY_TAU_MS,
    "rule": "trace = trace * exp(-dt/tau) + observed_pre_kc_spikes; "
            "on observed teacher spikes, weight *= exp(-eta * trace * teacher_spikes)",
    "interpretation": "Experimental spike-count eligibility depression on a caller-declared edge set.",
}


def _require_native(brain: Any) -> Any:
    try:
        native_module = importlib.import_module("doom.native")
        native_type = native_module.NativeBrain
    except (ImportError, AttributeError) as error:
        raise TypeError("pinned doom.native.NativeBrain is unavailable") from error
    if type(brain) is not native_type:
        raise TypeError("conditioning supports only the pinned doom.native.NativeBrain")
    return native_module


def _finite_number(value: Any, name: str, *, low: float, high: float) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return result


def _duration_steps(brain: Any, duration_ms: Any) -> tuple[float, int]:
    duration = _finite_number(duration_ms, "duration_ms", low=float(brain.dt), high=MAX_STEP_DURATION_MS)
    quotient = duration / float(brain.dt)
    steps = int(round(quotient))
    if not math.isclose(quotient, steps, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("duration_ms must be an exact multiple of the native dt")
    if float(brain.dt) != 0.1:
        raise ValueError("conditioning supports only the audited 0.1 ms NativeBrain clock")
    return duration, steps


def step_with_current(
    brain: Any,
    external_current: np.ndarray,
    duration_ms: float = 5.0,
) -> tuple[np.ndarray, float]:
    """Advance the exact native state using a caller-supplied current vector.

    This deliberately bypasses DOOMFLY's retinal low-pass, retinal current,
    lamina bias, and sugar encoder.  ``brain.luminance`` is therefore retained
    unchanged.  The caller owns every element of the supplied synthetic current.
    """

    native_module = _require_native(brain)
    if not isinstance(external_current, np.ndarray):
        raise TypeError("external_current must be a numpy.ndarray")
    if external_current.dtype != np.float32:
        raise ValueError("external_current must have dtype float32")
    if external_current.shape != (int(brain.n),):
        raise ValueError(f"external_current must have shape ({int(brain.n)},)")
    if not external_current.flags.c_contiguous:
        raise ValueError("external_current must be C-contiguous")
    if not np.isfinite(external_current).all():
        raise ValueError("external_current must contain only finite values")
    duration, steps = _duration_steps(brain, duration_ms)

    # All validation is complete before the first mutation.  The remaining
    # sequence matches NativeBrain.step after its sensory encoder has produced
    # ``drive``.
    brain.drive[:] = external_current
    brain.counts.fill(0)
    clock = np.asarray([brain.cursor], dtype=np.int64)
    arrays = [
        brain.ptr,
        brain.post,
        brain.weight,
        brain.v,
        brain.g,
        brain.refractory,
        brain.drive,
        brain.previous_drive,
        brain.queue,
        brain.queue_count,
        clock,
    ]
    started = time.perf_counter()
    native_module._f(
        brain.n,
        *[value.ctypes.data for value in arrays],
        steps,
        brain.dt,
        *[
            value.ctypes.data
            for value in [brain.counts, brain.active, brain.active_flag, brain.nactive, brain.last]
        ],
    )
    wall_seconds = time.perf_counter() - started
    brain.cursor = int(clock[0])
    brain.total_spikes += int(brain.counts.sum(dtype=np.int64))
    brain.sim_ms += steps * brain.dt
    return brain.counts.copy(), wall_seconds


def _array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def _array_spec(value: np.ndarray) -> dict[str, Any]:
    return {"dtype": value.dtype.str, "shape": list(value.shape), "sha256": _array_sha256(value)}


def _strict_index_array(value: Any, name: str) -> np.ndarray:
    if not isinstance(value, np.ndarray) or value.ndim != 1 or not np.issubdtype(value.dtype, np.integer):
        raise ValueError(f"{name} must be a one-dimensional integer numpy array")
    if np.issubdtype(value.dtype, np.unsignedinteger) and value.size and int(value.max()) > np.iinfo(np.int64).max:
        raise ValueError(f"{name} contains an index outside int64 range")
    return np.ascontiguousarray(value, dtype=np.int64)


class CandidateEligibilityPlasticity:
    """Local candidate-edge depression driven only by observed spike counts.

    The rule receives no cue identity, desired response, reward, body target, or
    action.  Which edges are eligible is an experimental structural hypothesis
    supplied by the caller and verified against the loaded CSR graph.
    """

    def __init__(
        self,
        brain: Any,
        eligible_edge_indices: np.ndarray,
        pre_kc_indices: np.ndarray,
        teacher_index: int,
        *,
        eta: float,
        minimum_fraction: float = 0.1,
        enabled: bool = True,
    ) -> None:
        _require_native(brain)
        edges = _strict_index_array(eligible_edge_indices, "eligible_edge_indices")
        pres = _strict_index_array(pre_kc_indices, "pre_kc_indices")
        if edges.size == 0:
            raise ValueError("eligible_edge_indices must not be empty")
        if edges.shape != pres.shape:
            raise ValueError("eligible_edge_indices and pre_kc_indices must align one-to-one")
        if len(np.unique(edges)) != len(edges):
            raise ValueError("eligible_edge_indices must be unique")
        if np.any(edges < 0) or np.any(edges >= len(brain.weight)):
            raise ValueError("eligible edge index is outside the graph")
        if np.any(pres < 0) or np.any(pres >= int(brain.n)):
            raise ValueError("pre-KC index is outside the graph")
        if isinstance(teacher_index, (bool, np.bool_)) or not isinstance(teacher_index, (int, np.integer)):
            raise ValueError("teacher_index must be an integer graph index")
        teacher = int(teacher_index)
        if teacher < 0 or teacher >= int(brain.n):
            raise ValueError("teacher_index is outside the graph")
        edge_sources = np.searchsorted(brain.ptr, edges, side="right") - 1
        if not np.array_equal(edge_sources, pres):
            raise ValueError("pre_kc_indices do not own the supplied CSR edge indices")
        eta_value = _finite_number(eta, "eta", low=ETA_MIN, high=ETA_MAX)
        minimum = _finite_number(
            minimum_fraction,
            "minimum_fraction",
            low=MINIMUM_FRACTION_MIN,
            high=MINIMUM_FRACTION_MAX,
        )
        if not isinstance(enabled, (bool, np.bool_)):
            raise ValueError("enabled must be boolean")
        base = np.ascontiguousarray(brain.weight[edges], dtype=np.float32)
        if not np.isfinite(base).all() or np.any(base == 0):
            raise ValueError("eligible edges must have finite nonzero base weights")

        self.brain = brain
        self.eligible_edge_indices = edges
        self.pre_kc_indices = pres
        self.teacher_index = teacher
        self.eta = eta_value
        self.minimum_fraction = minimum
        self.enabled = bool(enabled)
        self.base_weights = base.copy()
        self.current_weights = base.copy()
        self.trace = np.zeros(len(edges), dtype=np.float64)
        self.elapsed_ms = 0.0
        self.update_count = 0
        self.teacher_spikes_observed = 0
        self._identity = self._make_identity()

    def _make_identity(self) -> dict[str, Any]:
        return {
            "model": "doom.native.NativeBrain",
            "dt_ms": float(self.brain.dt),
            "neuron_count": int(self.brain.n),
            "edge_count": int(len(self.brain.weight)),
            "ids_sha256": _array_sha256(np.asarray(self.brain.ids)),
            "ptr_sha256": _array_sha256(np.asarray(self.brain.ptr)),
            "post_sha256": _array_sha256(np.asarray(self.brain.post)),
            "base_weight_sha256": _array_sha256(np.asarray(self.brain.weight)),
            "pre_kc_root_ids": [int(value) for value in self.brain.ids[self.pre_kc_indices]],
            "teacher_root_id": int(self.brain.ids[self.teacher_index]),
        }

    def _require_tracked_weights(self) -> None:
        actual = np.asarray(self.brain.weight[self.eligible_edge_indices], dtype=np.float32)
        if not np.array_equal(actual, self.current_weights):
            raise ValueError("eligible brain weights changed outside this plasticity state")

    def update(self, spike_counts: np.ndarray, duration_ms: float) -> dict[str, Any]:
        """Advance eligibility and, when enabled, apply teacher-gated depression."""

        if not isinstance(spike_counts, np.ndarray):
            raise TypeError("spike_counts must be a numpy.ndarray")
        if spike_counts.shape != (int(self.brain.n),) or not np.issubdtype(spike_counts.dtype, np.integer):
            raise ValueError(f"spike_counts must be an integer array with shape ({int(self.brain.n)},)")
        if np.any(spike_counts < 0):
            raise ValueError("spike_counts must be nonnegative")
        duration = _finite_number(duration_ms, "duration_ms", low=0.1, high=MAX_STEP_DURATION_MS)
        self._require_tracked_weights()

        pre_counts = np.asarray(spike_counts[self.pre_kc_indices], dtype=np.float64)
        teacher_count = int(spike_counts[self.teacher_index])
        decay = math.exp(-duration / ELIGIBILITY_TAU_MS)
        next_trace = self.trace * decay + pre_counts
        if not np.isfinite(next_trace).all():
            raise ValueError("eligibility trace would become nonfinite")

        next_weights = self.current_weights.copy()
        if self.enabled and teacher_count > 0:
            exponent = np.minimum(self.eta * next_trace * float(teacher_count), 745.0)
            fraction = np.asarray(next_weights / self.base_weights, dtype=np.float64) * np.exp(-exponent)
            fraction = np.clip(fraction, self.minimum_fraction, 1.0)
            next_weights = np.asarray(self.base_weights * fraction, dtype=np.float32)
            if not np.isfinite(next_weights).all():
                raise ValueError("plastic weight update would become nonfinite")

        # Computation and validation are complete before state or graph mutation.
        if self.enabled and teacher_count > 0:
            self.brain.weight[self.eligible_edge_indices] = next_weights
        self.trace[:] = next_trace
        self.current_weights[:] = next_weights
        self.elapsed_ms += duration
        self.update_count += 1
        self.teacher_spikes_observed += teacher_count
        changed = int(np.count_nonzero(self.current_weights != self.base_weights))
        return {
            "enabled": self.enabled,
            "duration_ms": duration,
            "teacher_spikes": teacher_count,
            "observed_pre_kc_spikes": int(pre_counts.sum(dtype=np.float64)),
            "eligible_edge_count": int(len(self.eligible_edge_indices)),
            "changed_edge_count": changed,
            "minimum_weight_fraction": float(np.min(self.current_weights / self.base_weights)),
        }

    observe = update

    def set_enabled(self, enabled: bool) -> None:
        if not isinstance(enabled, (bool, np.bool_)):
            raise ValueError("enabled must be boolean")
        self.enabled = bool(enabled)

    def state(self) -> dict[str, Any]:
        """Return the complete JSON-safe parameter and eligibility state."""

        self._require_tracked_weights()
        return {
            "schema": SCHEMA,
            "version": VERSION,
            "experimental": True,
            "learning_enabled": self.enabled,
            "rule_inputs": "observed spike counts only; no cue, desired response, target, reward, or action",
            "config": {
                "eligibility_tau_ms": ELIGIBILITY_TAU_MS,
                "eta": self.eta,
                "minimum_fraction": self.minimum_fraction,
            },
            "graph_identity": dict(self._identity),
            "eligible_edge_indices": self.eligible_edge_indices.tolist(),
            "pre_kc_indices": self.pre_kc_indices.tolist(),
            "teacher_index": self.teacher_index,
            "base_weights": [float(value) for value in self.base_weights],
            "current_weights": [float(value) for value in self.current_weights],
            "eligibility_trace": [float(value) for value in self.trace],
            "elapsed_ms": self.elapsed_ms,
            "update_count": self.update_count,
            "teacher_spikes_observed": self.teacher_spikes_observed,
        }

    def _persistence_arrays(self) -> dict[str, np.ndarray]:
        self._require_tracked_weights()
        return {
            "eligible_edge_indices": self.eligible_edge_indices.copy(),
            "pre_kc_indices": self.pre_kc_indices.copy(),
            "base_weights": self.base_weights.copy(),
            "current_weights": self.current_weights.copy(),
            "eligibility_trace": self.trace.copy(),
        }

    def export_state(self, path: str | os.PathLike[str]) -> Path:
        """Atomically publish a non-pickle plasticity state file."""

        arrays = self._persistence_arrays()
        metadata = self.state()
        metadata["created_utc"] = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        metadata["arrays"] = {name: _array_spec(value) for name, value in arrays.items()}
        # Lists are stored in typed arrays and omitted from the metadata copy.
        for name in ("eligible_edge_indices", "pre_kc_indices", "base_weights", "current_weights", "eligibility_trace"):
            metadata.pop(name)

        target = Path(path)
        if target.exists():
            raise FileExistsError(f"plasticity state destination already exists: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.partial")
        try:
            with temporary.open("wb") as handle:
                np.savez_compressed(
                    handle,
                    metadata=np.asarray(json.dumps(metadata, sort_keys=True, separators=(",", ":"))),
                    **arrays,
                )
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, target)
            temporary.unlink()
        finally:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        return target

    @classmethod
    def import_state(cls, brain: Any, path: str | os.PathLike[str]) -> "CandidateEligibilityPlasticity":
        """Validate a saved state fully, then apply it to a baseline brain."""

        _require_native(brain)
        required_arrays = {
            "eligible_edge_indices",
            "pre_kc_indices",
            "base_weights",
            "current_weights",
            "eligibility_trace",
        }
        try:
            with np.load(Path(path), allow_pickle=False) as saved:
                if set(saved.files) != required_arrays | {"metadata"}:
                    raise ValueError("plasticity state contains unexpected or missing arrays")
                raw_metadata = saved["metadata"]
                if raw_metadata.shape != () or raw_metadata.dtype.kind not in {"U", "S"}:
                    raise ValueError("plasticity metadata representation is invalid")
                metadata = json.loads(str(raw_metadata.item()))
                if not isinstance(metadata, dict):
                    raise ValueError("plasticity metadata must be an object")
                arrays = {name: np.asarray(saved[name]).copy() for name in required_arrays}
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise ValueError(f"invalid plasticity state: {error}") from error

        if metadata.get("schema") != SCHEMA or metadata.get("version") != VERSION:
            raise ValueError("unsupported plasticity state schema")
        expected_metadata = {
            "schema", "version", "experimental", "learning_enabled", "rule_inputs",
            "config", "graph_identity", "teacher_index", "elapsed_ms", "update_count",
            "teacher_spikes_observed", "created_utc", "arrays",
        }
        if set(metadata) != expected_metadata or metadata.get("experimental") is not True:
            raise ValueError("plasticity metadata contains unexpected or missing fields")
        config = metadata.get("config")
        if not isinstance(config, dict) or set(config) != {"eligibility_tau_ms", "eta", "minimum_fraction"}:
            raise ValueError("plasticity configuration is invalid")
        if config.get("eligibility_tau_ms") != ELIGIBILITY_TAU_MS:
            raise ValueError("plasticity eligibility time constant is incompatible")
        array_specs = metadata.get("arrays")
        if not isinstance(array_specs, dict) or set(array_specs) != required_arrays:
            raise ValueError("plasticity array manifest is incomplete")
        for name, value in arrays.items():
            if array_specs[name] != _array_spec(value):
                raise ValueError(f"plasticity array checksum or representation mismatch: {name}")
        if arrays["eligible_edge_indices"].dtype != np.int64 or arrays["pre_kc_indices"].dtype != np.int64:
            raise ValueError("plasticity index arrays have invalid dtype")
        if arrays["base_weights"].dtype != np.float32 or arrays["current_weights"].dtype != np.float32:
            raise ValueError("plasticity weight arrays have invalid dtype")
        if arrays["eligibility_trace"].dtype != np.float64:
            raise ValueError("plasticity trace has invalid dtype")
        if any(value.ndim != 1 for value in arrays.values()):
            raise ValueError("plasticity state arrays must be aligned one-dimensional vectors")
        vector_length = arrays["eligible_edge_indices"].shape[0]
        if any(value.shape != (vector_length,) for value in arrays.values()):
            raise ValueError("plasticity state arrays must be aligned one-dimensional vectors")

        instance = cls(
            brain,
            arrays["eligible_edge_indices"],
            arrays["pre_kc_indices"],
            metadata.get("teacher_index"),
            eta=config.get("eta"),
            minimum_fraction=config.get("minimum_fraction"),
            enabled=metadata.get("learning_enabled"),
        )
        if metadata.get("graph_identity") != instance._identity:
            raise ValueError("plasticity graph identity or root IDs do not match")
        if not np.array_equal(arrays["base_weights"], instance.base_weights):
            raise ValueError("plasticity base weights do not match the destination graph")
        current = arrays["current_weights"]
        trace = arrays["eligibility_trace"]
        if not np.isfinite(current).all() or not np.isfinite(trace).all() or np.any(trace < 0):
            raise ValueError("plasticity current weights or trace are invalid")
        fractions = np.asarray(current / instance.base_weights, dtype=np.float64)
        tolerance = 2 * np.finfo(np.float32).eps
        if np.any(fractions < instance.minimum_fraction - tolerance) or np.any(fractions > 1.0 + tolerance):
            raise ValueError("plasticity current weights violate configured base fractions")
        elapsed = _finite_number(metadata.get("elapsed_ms"), "elapsed_ms", low=0.0, high=1e15)
        update_count = metadata.get("update_count")
        teacher_total = metadata.get("teacher_spikes_observed")
        if (isinstance(update_count, bool) or not isinstance(update_count, int) or update_count < 0 or
                isinstance(teacher_total, bool) or not isinstance(teacher_total, int) or teacher_total < 0):
            raise ValueError("plasticity update counters are invalid")

        # No destination mutation occurs before every persisted value and graph
        # identity check above succeeds.
        brain.weight[instance.eligible_edge_indices] = current
        instance.current_weights[:] = current
        instance.trace[:] = trace
        instance.elapsed_ms = elapsed
        instance.update_count = update_count
        instance.teacher_spikes_observed = teacher_total
        return instance
