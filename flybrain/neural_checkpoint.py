"""Strict, neural-only checkpoints for the pinned native MaleCNS engine.

The checkpoint deliberately contains the simulator's dynamic neural state only.
It does not contain a body, decoder, arena, reward, plasticity, or learned
parameter state.  Graph, binary, and source identities are recorded so a file
cannot silently resume under a different model implementation.
"""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
import importlib
import json
import math
import os
from pathlib import Path
import uuid
from typing import Any

import numpy as np


SCHEMA = "flybrain.neural_checkpoint"
VERSION = 1

_ARRAY_FIELDS = (
    "v", "g", "refractory", "drive", "previous_drive", "queue",
    "queue_count", "counts", "luminance", "active", "active_flag",
    "nactive", "last",
)
_SCALAR_FIELDS = ("cursor", "sim_ms", "total_spikes")
_GRAPH_FIELDS = ("ptr", "post", "weight", "ids", "retina", "uv", "lamina", "sugar", "superclass")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def checkpoint_identity(brain: Any) -> dict[str, Any]:
    """Return the graph and fixed-dynamics identity used by checkpoint checks."""

    return _identity(brain)


def _array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def _array_spec(value: np.ndarray) -> dict[str, Any]:
    return {"dtype": value.dtype.str, "shape": list(value.shape)}


def _require_native(brain: Any) -> None:
    try:
        native_type = importlib.import_module("doom.native").NativeBrain
    except (ImportError, AttributeError) as error:
        raise TypeError("pinned doom.native.NativeBrain is unavailable") from error
    if type(brain) is not native_type:
        raise TypeError("neural checkpoints support only the pinned doom.native.NativeBrain")


def _identity(brain: Any) -> dict[str, Any]:
    _require_native(brain)
    native_module = importlib.import_module("doom.native")
    engine_module = importlib.import_module("doom.engine")
    native_path = Path(native_module.__file__).resolve()
    engine_path = Path(engine_module.__file__).resolve()
    source_root = native_path.parent.parent
    kernel_path = source_root / "doom" / "kernel.cpp"
    library_path = Path(native_module.LIBRARY).resolve()
    build = getattr(native_module, "BUILD", {})
    kernel_sha = _file_sha256(kernel_path)
    binary_sha = _file_sha256(library_path)
    if build.get("kernel_source_sha256") != kernel_sha or build.get("binary_sha256") != binary_sha:
        raise ValueError("NativeBrain build metadata does not match its source or loaded binary")
    dynamics = {
        "engine_py_sha256": _file_sha256(engine_path),
        "native_py_sha256": _file_sha256(native_path),
        "kernel_cpp_sha256": kernel_sha,
        "kernel_source_sha256": kernel_sha,
        "binary_sha256": binary_sha,
    }
    if not all(isinstance(value, str) and value for value in dynamics.values()):
        raise ValueError("NativeBrain build metadata is incomplete")
    graph = {}
    for name in _GRAPH_FIELDS:
        value = np.asarray(getattr(brain, name))
        graph[name] = {**_array_spec(value), "sha256": _array_sha256(value)}
    return {
        "model": "doom.native.NativeBrain",
        "dt_ms": float(brain.dt),
        "neuron_count": int(brain.n),
        "graph": graph,
        "dynamics": dynamics,
    }


def _state_arrays(brain: Any) -> dict[str, np.ndarray]:
    _require_native(brain)
    arrays = {name: np.asarray(getattr(brain, name)).copy() for name in _ARRAY_FIELDS}
    arrays.update({
        "cursor": np.asarray([int(brain.cursor)], dtype=np.int64),
        "sim_ms": np.asarray([float(brain.sim_ms)], dtype=np.float64),
        "total_spikes": np.asarray([int(brain.total_spikes)], dtype=np.int64),
    })
    return arrays


def _metadata(brain: Any, arrays: dict[str, np.ndarray]) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "created_utc": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "neural_only": True,
        "learning_active": False,
        "identity": _identity(brain),
        "arrays": {name: {**_array_spec(value), "sha256": _array_sha256(value)} for name, value in arrays.items()},
    }


def save_checkpoint(brain: Any, path: str | os.PathLike[str]) -> Path:
    """Atomically write a complete checkpoint and return its final path."""

    arrays = _state_arrays(brain)
    metadata = _metadata(brain, arrays)
    _validate_state(brain, arrays, metadata)
    target = Path(path)
    if target.exists():
        raise FileExistsError(f"checkpoint destination already exists: {target}")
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
        # Hard-link publication is exclusive on the NTFS workspace: a racing
        # writer cannot silently replace an already-published checkpoint.
        os.link(temporary, target)
        temporary.unlink()
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return target


def _read_metadata(saved: Any) -> dict[str, Any]:
    if "metadata" not in saved.files:
        raise ValueError("checkpoint metadata is missing")
    value = saved["metadata"]
    if value.shape != () or value.dtype.kind not in {"U", "S"}:
        raise ValueError("checkpoint metadata has an invalid representation")
    try:
        metadata = json.loads(str(value.item()))
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError("checkpoint metadata is not valid JSON") from error
    if not isinstance(metadata, dict):
        raise ValueError("checkpoint metadata must be an object")
    return metadata


def _validate_state(brain: Any, arrays: dict[str, np.ndarray], metadata: dict[str, Any]) -> None:
    expected_names = set(_ARRAY_FIELDS) | set(_SCALAR_FIELDS)
    if set(arrays) != expected_names:
        raise ValueError("checkpoint contains an incomplete or unexpected state")
    specs = metadata.get("arrays")
    if not isinstance(specs, dict) or set(specs) != expected_names:
        raise ValueError("checkpoint array manifest is incomplete")
    expected = _state_arrays(brain)
    for name in expected_names:
        value = arrays[name]
        target = expected[name]
        spec = specs.get(name)
        if not isinstance(spec, dict) or spec.get("dtype") != value.dtype.str or spec.get("shape") != list(value.shape):
            raise ValueError(f"checkpoint array metadata mismatch: {name}")
        if value.dtype != target.dtype or value.shape != target.shape:
            raise ValueError(f"checkpoint array shape or dtype mismatch: {name}")
        if spec.get("sha256") != _array_sha256(value):
            raise ValueError(f"checkpoint array checksum mismatch: {name}")
        if np.issubdtype(value.dtype, np.floating) and not np.isfinite(value).all():
            raise ValueError(f"checkpoint contains nonfinite values: {name}")

    n = int(brain.n)
    cursor = int(arrays["cursor"][0])
    sim_ms = float(arrays["sim_ms"][0])
    total_spikes = int(arrays["total_spikes"][0])
    if cursor < 0 or not math.isfinite(sim_ms) or sim_ms < 0 or total_spikes < 0:
        raise ValueError("checkpoint clock or spike total is invalid")
    if not math.isclose(sim_ms, cursor * float(brain.dt), rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("checkpoint simulation clock disagrees with cursor and dt")
    if np.any(arrays["refractory"] < 0) or np.any(arrays["counts"] < 0):
        raise ValueError("checkpoint refractory or spike counts are invalid")
    if np.any(arrays["active_flag"] > 1) or np.any(arrays["queue_count"] < 0) or np.any(arrays["queue_count"] > n):
        raise ValueError("checkpoint active flags or queue counts are invalid")
    nactive = int(arrays["nactive"][0])
    if not 0 <= nactive <= n:
        raise ValueError("checkpoint active count is invalid")
    active_prefix = arrays["active"][:nactive]
    if np.any(active_prefix < 0) or np.any(active_prefix >= n) or len(np.unique(active_prefix)) != nactive:
        raise ValueError("checkpoint active list is invalid")
    if np.count_nonzero(arrays["active_flag"]) != nactive or not np.all(arrays["active_flag"][active_prefix] == 1):
        raise ValueError("checkpoint active list and flags disagree")
    for slot, count in enumerate(arrays["queue_count"]):
        queued = arrays["queue"][slot, :int(count)]
        if np.any(queued < 0) or np.any(queued >= n):
            raise ValueError("checkpoint contains an invalid queued neuron")
    if np.any(arrays["last"] < -1) or np.any(arrays["last"] > cursor):
        raise ValueError("checkpoint last-event clocks are invalid")


def load_checkpoint(brain: Any, path: str | os.PathLike[str]) -> dict[str, Any]:
    """Validate and restore a checkpoint without mutating on validation failure."""

    _require_native(brain)
    try:
        with np.load(Path(path), allow_pickle=False) as saved:
            metadata = _read_metadata(saved)
            if metadata.get("schema") != SCHEMA or metadata.get("version") != VERSION:
                raise ValueError("unsupported neural checkpoint schema")
            if metadata.get("neural_only") is not True or metadata.get("learning_active") is not False:
                raise ValueError("checkpoint is not a fixed neural-only state")
            if metadata.get("identity") != _identity(brain):
                raise ValueError("checkpoint provenance does not match this NativeBrain")
            expected_names = set(_ARRAY_FIELDS) | set(_SCALAR_FIELDS)
            if set(saved.files) != expected_names | {"metadata"}:
                raise ValueError("checkpoint contains unexpected arrays")
            arrays = {name: np.asarray(saved[name]).copy() for name in expected_names}
            _validate_state(brain, arrays, metadata)
    except (OSError, ValueError, KeyError, TypeError) as error:
        if isinstance(error, ValueError) and str(error).startswith("checkpoint"):
            raise
        raise ValueError(f"invalid neural checkpoint: {error}") from error

    # Every check above is complete before the first destination assignment.
    for name in _ARRAY_FIELDS:
        getattr(brain, name)[:] = arrays[name]
    brain.cursor = int(arrays["cursor"][0])
    brain.sim_ms = float(arrays["sim_ms"][0])
    brain.total_spikes = int(arrays["total_spikes"][0])
    return metadata
