"""One atomic, hash-bound, non-pickle checkpoint for a whole FlyBrain individual.

The file holds, in one NPZ archive with a JSON manifest:

* ``neural``      the pinned NativeBrain dynamic state, produced and consumed
                  by :mod:`flybrain.neural_checkpoint` unchanged (embedded bytes);
* ``damping``     the :class:`flybrain.damped.Damping` resource, resource_time
                  and adapt arrays plus its parameters and kernel identity, read
                  through the public attributes only;
* ``plasticity``  a :class:`flybrain.conditioning.CandidateEligibilityPlasticity`
                  state produced by ``export_state`` and restored by
                  ``import_state`` (embedded bytes), when an instance is given;
* ``decoder``     the :class:`flybrain.neural_runtime.FixedReadoutDecoder`
                  exponential rate memory and its readout table;
* ``controller``  the :class:`flybrain.controller.FastHybridTurningController`
                  CPG phases, magnitudes and correction state;
* ``body``        the MuJoCo integration state vector (time, qpos, qvel, act,
                  warmstart, ctrl, applied forces, mocap, userdata) of a FlyGym
                  ``Simulation`` and its compiled-model identity;
* ``world``       a caller-supplied JSON description of the arena (for example
                  the compiled landmark geometry), compared on restore.

Every array is listed in the manifest with dtype, shape and SHA-256, and the
manifest itself carries a digest over the whole section set, so a partial or
edited file is rejected.  Loading validates every section before the first
destination mutation.  The saver publishes exclusively to a new path.

What this file does not contain is stated in
``docs/findings/2026-09-13-organism-persistence.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any
import uuid

import numpy as np

from flybrain import damped as _damped
from flybrain.neural_checkpoint import (
    SCHEMA as NEURAL_SCHEMA,
    VERSION as NEURAL_VERSION,
    checkpoint_identity,
    load_checkpoint as load_neural_checkpoint,
    save_checkpoint as save_neural_checkpoint,
)


SCHEMA = "flybrain.organism_checkpoint"
VERSION = 1
SECTIONS = ("neural", "damping", "plasticity", "decoder", "controller", "body", "world")

_DAMPING_ARRAYS = {"resource": np.float32, "resource_time": np.int64, "adapt": np.float32, "gap_current": np.float32, "g2": np.float32}
# Gap-junction declaration arrays have variable length (one entry per coupled cell or pair).
_DAMPING_GAP_ARRAYS = {"gap_cells": np.int32, "gap_ptr": np.int64, "gap_post": np.int32, "gap_coef": np.float32, "slow_flag": np.uint8}
_DAMPING_PARAMETERS = {"depress_factor", "tau_rec_ms", "adapt_b", "tau_adapt_ms", "gap_coupled_cells", "gap_edges",
                       "slow_edges", "slow_fraction", "tau_slow_ms", "adapt_per_cell", "v_floor", "slow_conductance",
                       "slow_conductance_max", "presyn", "presyn_l_half_hz", "presyn_f_min", "presyn_tau_rise_ms",
                       "presyn_tau_decay_ms", "graded_cells", "graded_rate"}
_CONTROLLER_STATE = {"phases": np.float64, "magnitudes": np.float64, "retraction": np.float64,
                     "stumbling": np.float64, "persistence": np.int64}
_CONTROLLER_FIXED = ("base_freqs", "coupling_weights", "phase_biases", "convergence_coefs",
                     "spline_x", "spline_coeffs", "neutral_pose", "swing_ends", "correction_vectors", "output_map")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _array_sha256(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value)
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def _array_spec(value: np.ndarray) -> dict[str, Any]:
    return {"dtype": value.dtype.str, "shape": list(value.shape), "sha256": _array_sha256(value)}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _bytes_array(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype=np.uint8).copy()


def _json_safe(value: Any, name: str) -> Any:
    try:
        text = _canonical(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be JSON-serialisable without NaN or infinity") from error
    return json.loads(text)


def _finite_scalar(value: Any, name: str) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


# --------------------------------------------------------------------------- #
# Section capture (read-only on the source objects)                             #
# --------------------------------------------------------------------------- #

def damping_kernel_identity(kernel_binary: str | os.PathLike[str] = _damped.KERNEL_BINARY) -> dict[str, Any]:
    """Identity of the damped kernel binary bound to the reviewed source file."""

    binary = Path(kernel_binary).resolve()
    record_path = binary.with_suffix(".dll.json")
    if not binary.is_file() or not record_path.is_file():
        raise FileNotFoundError(f"damped kernel binary or build record is missing: {binary}")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    source_sha = _file_sha256(_damped.KERNEL_SOURCE)
    binary_sha = _file_sha256(binary)
    if record.get("kernel_source_sha256") != source_sha or record.get("binary_sha256") != binary_sha:
        raise ValueError("damped kernel build record does not match its source and binary")
    return {
        "kernel_source_sha256": source_sha,
        "binary_sha256": binary_sha,
        "model_revision": record.get("model_revision"),
        "spec": record.get("spec"),
        "damped_py_sha256": _file_sha256(Path(_damped.__file__).resolve()),
    }


def _capture_damping(damping: Any, brain: Any, kernel_binary: str | os.PathLike[str]) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    if type(damping) is not _damped.Damping:
        raise TypeError("damping must be a flybrain.damped.Damping instance")
    if damping.brain is not brain:
        raise ValueError("damping is attached to a different brain than the one being saved")
    arrays = {}
    for name, dtype in _DAMPING_ARRAYS.items():
        value = np.asarray(getattr(damping, name))
        if value.dtype != dtype or value.shape != (int(brain.n),):
            raise ValueError(f"damping.{name} has an unexpected dtype or shape")
        arrays[f"damping.{name}"] = np.ascontiguousarray(value).copy()
    for name, dtype in _DAMPING_GAP_ARRAYS.items():
        value = np.asarray(getattr(damping, name))
        if value.dtype != dtype or value.ndim != 1:
            raise ValueError(f"damping.{name} has an unexpected dtype or shape")
        arrays[f"damping.{name}"] = np.ascontiguousarray(value).copy()
    arrays["damping.graded_cells"] = np.ascontiguousarray(damping.graded_cells, dtype=np.int32).copy()
    arrays["damping.ln_trace"] = np.ascontiguousarray(damping.ln_trace, dtype=np.float32).copy()
    arrays["damping.presyn_edge"] = (np.zeros(0, dtype=np.uint8) if damping.presyn_edge is None else damping.presyn_edge.copy())
    arrays["damping.ln_cell"] = (np.zeros(0, dtype=np.uint8) if damping.ln_cell is None else damping.ln_cell.copy())
    per_cell = damping.adapt_b_cell
    arrays["damping.adapt_b_cell"] = (np.zeros(int(brain.n), dtype=np.float32) if per_cell is None
                                      else np.ascontiguousarray(per_cell, dtype=np.float32).copy())
    metadata = {
        "parameters": damping.parameters(),
        "neuron_count": int(brain.n),
        "kernel": damping_kernel_identity(kernel_binary),
    }
    _validate_damping_arrays(arrays, metadata, int(brain.n), int(brain.cursor))
    return arrays, metadata


def _validate_damping_arrays(arrays: dict[str, np.ndarray], metadata: dict[str, Any], n: int, cursor: int) -> None:
    parameters = metadata.get("parameters")
    if not isinstance(parameters, dict) or set(parameters) != _DAMPING_PARAMETERS:
        raise ValueError("damping parameters are incomplete")
    for name, value in parameters.items():
        if name in ("adapt_per_cell", "presyn"):
            if not isinstance(value, bool):
                raise ValueError(f"damping parameter {name} must be boolean")
            continue
        _finite_scalar(value, f"damping parameter {name}")
    for name in ("damping.ln_trace", "damping.presyn_edge", "damping.ln_cell", "damping.graded_cells"):
        if arrays.get(name) is None or arrays[name].ndim != 1:
            raise ValueError(f"damping array {name} is missing or malformed")
    per_cell = arrays.get("damping.adapt_b_cell")
    if per_cell is None or per_cell.dtype != np.float32 or per_cell.shape != (n,) or not np.isfinite(per_cell).all() or np.any(per_cell < 0):
        raise ValueError("damping per-cell adaptation array is missing or malformed")
    if metadata.get("neuron_count") != n:
        raise ValueError("damping neuron count does not match the brain")
    for name, dtype in _DAMPING_ARRAYS.items():
        value = arrays.get(f"damping.{name}")
        if value is None or value.dtype != dtype or value.shape != (n,):
            raise ValueError(f"damping array {name} is missing or malformed")
    resource = arrays["damping.resource"]
    resource_time = arrays["damping.resource_time"]
    adapt = arrays["damping.adapt"]
    if not np.isfinite(resource).all() or np.any(resource <= 0.0) or np.any(resource > 1.0):
        raise ValueError("damping resource must lie in (0, 1]")
    if np.any(resource_time < 0) or np.any(resource_time > cursor):
        raise ValueError("damping resource_time must lie within the neural clock")
    if not np.isfinite(adapt).all() or np.any(adapt < 0.0):
        raise ValueError("damping adaptation must be finite and nonnegative")
    for name, dtype in _DAMPING_GAP_ARRAYS.items():
        value = arrays.get(f"damping.{name}")
        if value is None or value.dtype != dtype or value.ndim != 1:
            raise ValueError(f"damping gap array {name} is missing or malformed")
    cells, ptr, post, coef = (arrays[f"damping.{k}"] for k in ("gap_cells", "gap_ptr", "gap_post", "gap_coef"))
    if len(ptr) != len(cells) + 1 or ptr[0] != 0 or ptr[-1] != len(post) or len(post) != len(coef) or np.any(np.diff(ptr) < 0):
        raise ValueError("damping gap junction arrays are inconsistent")
    if len(cells) and (cells.min() < 0 or cells.max() >= n or post.min() < 0 or post.max() >= n):
        raise ValueError("damping gap junction indices are outside the graph")
    if not np.isfinite(coef).all() or np.any(coef <= 0.0) or np.any(coef >= 1.0):
        raise ValueError("damping gap coefficients must lie in (0, 1)")
    if not np.isfinite(arrays["damping.gap_current"]).all():
        raise ValueError("damping gap current must be finite")
    if parameters["gap_coupled_cells"] != len(cells) or parameters["gap_edges"] != len(post):
        raise ValueError("damping gap junction counts do not match the arrays")


def _capture_neural(brain: Any, scratch_dir: Path) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    temporary = scratch_dir / f".neural.{uuid.uuid4().hex}.partial.npz"
    try:
        save_neural_checkpoint(brain, temporary)
        payload = temporary.read_bytes()
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    arrays = {"neural.checkpoint_npz": _bytes_array(payload)}
    metadata = {
        "schema": NEURAL_SCHEMA,
        "version": NEURAL_VERSION,
        "identity": checkpoint_identity(brain),
        "cursor": int(brain.cursor),
        "sim_ms": float(brain.sim_ms),
        "total_spikes": int(brain.total_spikes),
        "npz_sha256": hashlib.sha256(payload).hexdigest(),
    }
    return arrays, metadata


def _capture_plasticity(plasticity: Any, brain: Any, scratch_dir: Path) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    from flybrain.conditioning import CandidateEligibilityPlasticity

    if type(plasticity) is not CandidateEligibilityPlasticity:
        raise TypeError("plasticity must be a CandidateEligibilityPlasticity instance")
    if plasticity.brain is not brain:
        raise ValueError("plasticity is attached to a different brain than the one being saved")
    temporary = scratch_dir / f".plasticity.{uuid.uuid4().hex}.partial.npz"
    try:
        plasticity.export_state(temporary)
        payload = temporary.read_bytes()
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    state = plasticity.state()
    metadata = {
        "schema": state["schema"],
        "version": state["version"],
        "learning_enabled": bool(state["learning_enabled"]),
        "config": state["config"],
        "graph_identity": state["graph_identity"],
        "teacher_index": int(state["teacher_index"]),
        "eligible_edge_count": int(len(plasticity.eligible_edge_indices)),
        "changed_edge_count": int(np.count_nonzero(plasticity.current_weights != plasticity.base_weights)),
        "elapsed_ms": float(state["elapsed_ms"]),
        "update_count": int(state["update_count"]),
        "teacher_spikes_observed": int(state["teacher_spikes_observed"]),
        "npz_sha256": hashlib.sha256(payload).hexdigest(),
    }
    return {"plasticity.state_npz": _bytes_array(payload)}, metadata


def _capture_decoder(decoder: Any) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    from flybrain.neural_runtime import READOUT_TAU_S, FixedReadoutDecoder

    if type(decoder) is not FixedReadoutDecoder:
        raise TypeError("decoder must be a flybrain.neural_runtime.FixedReadoutDecoder instance")
    rates = np.asarray(decoder.rates)
    readouts = _json_safe(decoder.readouts, "decoder readouts")
    if rates.dtype != np.float64 or rates.shape != (len(readouts),):
        raise ValueError("decoder rates do not align with its readout table")
    arrays = {"decoder.rates": np.ascontiguousarray(rates).copy()}
    metadata = {"readouts": readouts, "readout_tau_s": float(READOUT_TAU_S), "readout_count": len(readouts)}
    _validate_decoder_arrays(arrays, metadata)
    return arrays, metadata


def _validate_decoder_arrays(arrays: dict[str, np.ndarray], metadata: dict[str, Any]) -> None:
    readouts = metadata.get("readouts")
    if not isinstance(readouts, list) or metadata.get("readout_count") != len(readouts):
        raise ValueError("decoder readout table is malformed")
    rates = arrays.get("decoder.rates")
    if rates is None or rates.dtype != np.float64 or rates.shape != (len(readouts),):
        raise ValueError("decoder rates are missing or malformed")
    if not np.isfinite(rates).all() or np.any(rates < 0.0):
        raise ValueError("decoder rates must be finite and nonnegative")


def _controller_identity(controller: Any) -> dict[str, Any]:
    identity: dict[str, Any] = {"timestep": _finite_scalar(controller.timestep, "controller timestep")}
    for name in _CONTROLLER_FIXED:
        identity[name] = _array_spec(np.asarray(getattr(controller, name)))
    return identity


def _capture_controller(controller: Any) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    from flybrain.controller import FastHybridTurningController

    if type(controller) is not FastHybridTurningController:
        raise TypeError("controller must be a flybrain.controller.FastHybridTurningController instance")
    arrays = {}
    for name, dtype in _CONTROLLER_STATE.items():
        value = np.asarray(getattr(controller, name))
        if value.dtype != dtype or value.shape != (6,):
            raise ValueError(f"controller.{name} has an unexpected dtype or shape")
        arrays[f"controller.{name}"] = np.ascontiguousarray(value).copy()
    metadata = {"identity": _controller_identity(controller)}
    _validate_controller_arrays(arrays, metadata)
    return arrays, metadata


def _validate_controller_arrays(arrays: dict[str, np.ndarray], metadata: dict[str, Any]) -> None:
    if not isinstance(metadata.get("identity"), dict):
        raise ValueError("controller identity is missing")
    for name, dtype in _CONTROLLER_STATE.items():
        value = arrays.get(f"controller.{name}")
        if value is None or value.dtype != dtype or value.shape != (6,):
            raise ValueError(f"controller array {name} is missing or malformed")
        if np.issubdtype(dtype, np.floating) and not np.isfinite(value).all():
            raise ValueError(f"controller array {name} contains nonfinite values")
    if np.any(arrays["controller.persistence"] < 0) or np.any(arrays["controller.retraction"] < 0) \
            or np.any(arrays["controller.stumbling"] < 0):
        raise ValueError("controller correction state must be nonnegative")


def _body_identity(model: Any) -> dict[str, Any]:
    import mujoco

    return {
        "mujoco_version": str(mujoco.__version__),
        "model_signature": int(model.signature),
        "nq": int(model.nq), "nv": int(model.nv), "na": int(model.na), "nu": int(model.nu),
        "nmocap": int(model.nmocap), "nuserdata": int(model.nuserdata), "nplugin": int(model.nplugin),
        "nbody": int(model.nbody), "ngeom": int(model.ngeom), "npair": int(model.npair),
        "timestep": float(model.opt.timestep), "integrator": int(model.opt.integrator),
        "state_spec": "mjSTATE_INTEGRATION",
        "state_size": int(mujoco.mj_stateSize(model, mujoco.mjtState.mjSTATE_INTEGRATION)),
    }


def pending_observation_vector(reader: Any) -> np.ndarray:
    """The controller inputs the uninterrupted loop would read next, as one float64 vector.

    Layout: thorax_z (1), tarsus5_z (6), stumbling contact forces (6x3x3 = 54),
    heading (3).  ``FastObservationReader.read`` returns views of derived MuJoCo
    quantities computed by the forward pass at the start of the last physics
    step; they are one physics step older than the integration state and are
    not recomputed identically by ``mj_forward`` at the restored state.
    """

    thorax_z, tarsus5_z, forces, heading = reader.read()
    vector = np.concatenate([np.asarray([thorax_z], dtype=np.float64),
                             np.asarray(tarsus5_z, dtype=np.float64).reshape(-1),
                             np.asarray(forces, dtype=np.float64).reshape(-1),
                             np.asarray(heading, dtype=np.float64).reshape(-1)])
    if vector.shape != (64,) or not np.isfinite(vector).all():
        raise ValueError("pending observation is malformed")
    return vector


def unpack_pending_observation(vector: np.ndarray) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Inverse of :func:`pending_observation_vector` for the first post-restore controller step."""

    vector = np.asarray(vector, dtype=np.float64)
    if vector.shape != (64,):
        raise ValueError("pending observation must have 64 entries")
    return (float(vector[0]), vector[1:7].copy(), vector[7:61].reshape(6, 3, 3).copy(), vector[61:64].copy())


def _capture_body(body: Any, reader: Any | None) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    import mujoco

    model = getattr(body, "mj_model", None)
    data = getattr(body, "mj_data", None)
    if not isinstance(model, mujoco.MjModel) or not isinstance(data, mujoco.MjData):
        raise TypeError("body must expose mj_model and mj_data (a FlyGym Simulation)")
    identity = _body_identity(model)
    state = np.empty(identity["state_size"], dtype=np.float64)
    mujoco.mj_getState(model, data, state, mujoco.mjtState.mjSTATE_INTEGRATION)
    if not np.isfinite(state).all():
        raise ValueError("body integration state contains nonfinite values")
    arrays = {"body.integration_state": state}
    if reader is not None:
        from flybrain.controller import FastObservationReader
        if type(reader) is not FastObservationReader or reader.sim is not body:
            raise TypeError("reader must be a FastObservationReader attached to the saved body")
        arrays["body.pending_observation"] = pending_observation_vector(reader)
    metadata = {
        "identity": identity,
        "time_s": float(data.time),
        "ncon_at_capture": int(data.ncon),
        "pending_observation": reader is not None,
        "restore_rule": "mj_setState(mjSTATE_INTEGRATION) then mj_forward; derived kinematics, contacts and "
                        "constraint forces are recomputed at the restored state, not copied. The stored "
                        "pending observation, when present, is what the uninterrupted controller step would "
                        "have read and must be fed to the first post-restore controller step for exactness",
    }
    return arrays, metadata


def _validate_body_arrays(arrays: dict[str, np.ndarray], metadata: dict[str, Any]) -> None:
    identity = metadata.get("identity")
    if not isinstance(identity, dict) or not isinstance(identity.get("state_size"), int):
        raise ValueError("body identity is missing")
    state = arrays.get("body.integration_state")
    if state is None or state.dtype != np.float64 or state.shape != (identity["state_size"],):
        raise ValueError("body integration state is missing or malformed")
    if not np.isfinite(state).all():
        raise ValueError("body integration state contains nonfinite values")
    time_s = _finite_scalar(metadata.get("time_s"), "body time")
    if state[0] != time_s:
        raise ValueError("body time disagrees with the integration state vector")
    pending = arrays.get("body.pending_observation")
    if bool(metadata.get("pending_observation")) != (pending is not None):
        raise ValueError("body pending observation flag disagrees with the stored arrays")
    if pending is not None and (pending.dtype != np.float64 or pending.shape != (64,) or not np.isfinite(pending).all()):
        raise ValueError("body pending observation is malformed")


# --------------------------------------------------------------------------- #
# Save                                                                          #
# --------------------------------------------------------------------------- #

def _manifest(arrays: dict[str, np.ndarray], sections: dict[str, Any], clock: dict[str, Any],
              note: str | None) -> dict[str, Any]:
    array_specs = {name: _array_spec(value) for name, value in arrays.items()}
    binding = hashlib.sha256(_canonical({"arrays": array_specs, "sections": sections}).encode("utf-8")).hexdigest()
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "created_utc": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "organism_checkpoint_py_sha256": _file_sha256(Path(__file__).resolve()),
        "present_sections": sorted(sections),
        "sections": sections,
        "clock": clock,
        "arrays": array_specs,
        "organism_sha256": binding,
        "note": note,
        "not_contained": [
            "neural graph, weights outside the plasticity edge set, source files and binaries (identity-checked, not stored)",
            "MuJoCo derived quantities (kinematics, contacts, constraint forces) and renderer state",
            "FlyRuntime/NeuralRuntime service state: HTTP bridge id and sequence, pause flags, recordings, stimulus schedule",
            "wall-clock timers and process identity",
        ],
    }


def save_organism_checkpoint(
    path: str | os.PathLike[str],
    *,
    brain: Any,
    damping: Any | None = None,
    plasticity: Any | None = None,
    decoder: Any | None = None,
    controller: Any | None = None,
    body: Any | None = None,
    reader: Any | None = None,
    world: dict[str, Any] | None = None,
    kernel_binary: str | os.PathLike[str] = _damped.KERNEL_BINARY,
    note: str | None = None,
) -> Path:
    """Atomically write one hash-bound checkpoint for every supplied component."""

    target = Path(path)
    if target.exists():
        raise FileExistsError(f"organism checkpoint destination already exists: {target}")
    if note is not None and not isinstance(note, str):
        raise TypeError("note must be a string or None")
    target.parent.mkdir(parents=True, exist_ok=True)

    arrays: dict[str, np.ndarray] = {}
    sections: dict[str, Any] = {}
    neural_arrays, sections["neural"] = _capture_neural(brain, target.parent)
    arrays.update(neural_arrays)
    if damping is not None:
        damping_arrays, sections["damping"] = _capture_damping(damping, brain, kernel_binary)
        arrays.update(damping_arrays)
    if plasticity is not None:
        plasticity_arrays, sections["plasticity"] = _capture_plasticity(plasticity, brain, target.parent)
        arrays.update(plasticity_arrays)
    if decoder is not None:
        decoder_arrays, sections["decoder"] = _capture_decoder(decoder)
        arrays.update(decoder_arrays)
    if controller is not None:
        controller_arrays, sections["controller"] = _capture_controller(controller)
        arrays.update(controller_arrays)
    if reader is not None and body is None:
        raise ValueError("reader requires body")
    if body is not None:
        body_arrays, sections["body"] = _capture_body(body, reader)
        arrays.update(body_arrays)
    if world is not None:
        if not isinstance(world, dict):
            raise TypeError("world must be a JSON-serialisable dict")
        sections["world"] = {"description": _json_safe(world, "world")}
    clock = {
        "neural_sim_ms": float(brain.sim_ms),
        "neural_cursor": int(brain.cursor),
        "neural_dt_ms": float(brain.dt),
        "body_time_s": sections["body"]["time_s"] if "body" in sections else None,
    }
    manifest = _manifest(arrays, sections, clock, note)

    temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.partial")
    try:
        with temporary.open("wb") as handle:
            np.savez_compressed(handle, metadata=np.asarray(_canonical(manifest)), **arrays)
            handle.flush()
            os.fsync(handle.fileno())
        # Exclusive hard-link publication, as in neural_checkpoint: a racing
        # writer cannot silently replace an already-published checkpoint.
        os.link(temporary, target)
        temporary.unlink()
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
    return target


# --------------------------------------------------------------------------- #
# Load                                                                          #
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class OrganismRestore:
    metadata: dict[str, Any]
    restored_sections: tuple[str, ...]
    plasticity: Any | None
    pending_observation: np.ndarray | None


def read_manifest(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Read and hash-check the manifest and arrays without touching any destination."""

    with np.load(Path(path), allow_pickle=False) as saved:
        manifest, _ = _read_and_check(saved)
    return manifest


def _read_and_check(saved: Any) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    if "metadata" not in saved.files:
        raise ValueError("organism checkpoint manifest is missing")
    raw = saved["metadata"]
    if raw.shape != () or raw.dtype.kind not in {"U", "S"}:
        raise ValueError("organism checkpoint manifest has an invalid representation")
    try:
        manifest = json.loads(str(raw.item()))
    except (TypeError, ValueError, json.JSONDecodeError) as error:
        raise ValueError("organism checkpoint manifest is not valid JSON") from error
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or manifest.get("version") != VERSION:
        raise ValueError("unsupported organism checkpoint schema")
    sections = manifest.get("sections")
    specs = manifest.get("arrays")
    if not isinstance(sections, dict) or not isinstance(specs, dict):
        raise ValueError("organism checkpoint manifest is incomplete")
    if set(sections) - set(SECTIONS) or "neural" not in sections:
        raise ValueError("organism checkpoint sections are invalid")
    if manifest.get("present_sections") != sorted(sections):
        raise ValueError("organism checkpoint section list disagrees with its manifest")
    binding = hashlib.sha256(_canonical({"arrays": specs, "sections": sections}).encode("utf-8")).hexdigest()
    if manifest.get("organism_sha256") != binding:
        raise ValueError("organism checkpoint binding digest mismatch")
    if set(saved.files) != set(specs) | {"metadata"}:
        raise ValueError("organism checkpoint contains unexpected or missing arrays")
    arrays: dict[str, np.ndarray] = {}
    for name, spec in specs.items():
        value = np.asarray(saved[name]).copy()
        if not isinstance(spec, dict) or spec.get("dtype") != value.dtype.str or spec.get("shape") != list(value.shape):
            raise ValueError(f"organism checkpoint array metadata mismatch: {name}")
        if spec.get("sha256") != _array_sha256(value):
            raise ValueError(f"organism checkpoint array checksum mismatch: {name}")
        section = name.split(".", 1)[0]
        if section not in sections:
            raise ValueError(f"organism checkpoint array belongs to an absent section: {name}")
        arrays[name] = value
    return manifest, arrays


def _write_temporary(directory: Path, prefix: str, payload: np.ndarray, expected_sha256: Any) -> Path:
    data = payload.tobytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"embedded {prefix} archive digest mismatch")
    temporary = directory / f".{prefix}.{uuid.uuid4().hex}.restore.npz"
    temporary.write_bytes(data)
    return temporary


def _precheck_neural(brain: Any, section: dict[str, Any], scratch: Path) -> None:
    """Check the embedded neural archive against this brain before any mutation.

    The embedded weight hash may legitimately differ from the destination
    until the plasticity section has been applied, so the graph identity is
    compared with the weight entry excluded here; the full comparison is made
    by ``neural_checkpoint.load_checkpoint`` after plasticity restoration.
    """

    from flybrain.neural_checkpoint import _read_metadata, _validate_state

    expected = checkpoint_identity(brain)
    with np.load(scratch, allow_pickle=False) as saved:
        metadata = _read_metadata(saved)
        if metadata.get("schema") != NEURAL_SCHEMA or metadata.get("version") != NEURAL_VERSION:
            raise ValueError("embedded neural checkpoint schema is unsupported")
        identity = metadata.get("identity")
        if not isinstance(identity, dict) or identity != section.get("identity"):
            raise ValueError("embedded neural identity disagrees with the organism manifest")
        recorded = {key: value for key, value in identity.items() if key != "graph"}
        current = {key: value for key, value in expected.items() if key != "graph"}
        recorded_graph = {key: value for key, value in identity.get("graph", {}).items() if key != "weight"}
        current_graph = {key: value for key, value in expected["graph"].items() if key != "weight"}
        if recorded != current or recorded_graph != current_graph:
            raise ValueError("embedded neural checkpoint provenance does not match this NativeBrain")
        names = set(saved.files) - {"metadata"}
        arrays = {name: np.asarray(saved[name]).copy() for name in names}
        _validate_state(brain, arrays, metadata)
    if int(section.get("cursor")) != int(arrays["cursor"][0]) or float(section.get("sim_ms")) != float(arrays["sim_ms"][0]):
        raise ValueError("embedded neural clock disagrees with the organism manifest")


def _precheck_plasticity(brain: Any, section: dict[str, Any], scratch: Path) -> None:
    from flybrain.conditioning import SCHEMA as PLASTICITY_SCHEMA, VERSION as PLASTICITY_VERSION

    with np.load(scratch, allow_pickle=False) as saved:
        raw = saved["metadata"] if "metadata" in saved.files else None
        if raw is None or raw.shape != ():
            raise ValueError("embedded plasticity archive lacks metadata")
        metadata = json.loads(str(raw.item()))
    if metadata.get("schema") != PLASTICITY_SCHEMA or metadata.get("version") != PLASTICITY_VERSION:
        raise ValueError("embedded plasticity schema is unsupported")
    for key in ("learning_enabled", "config", "graph_identity", "teacher_index", "elapsed_ms",
                "update_count", "teacher_spikes_observed"):
        if metadata.get(key) != section.get(key):
            raise ValueError(f"embedded plasticity metadata disagrees with the organism manifest: {key}")
    identity = metadata["graph_identity"]
    if identity.get("neuron_count") != int(brain.n) or identity.get("edge_count") != int(len(brain.weight)) \
            or identity.get("ids_sha256") != _array_sha256(np.asarray(brain.ids)) \
            or identity.get("base_weight_sha256") != _array_sha256(np.asarray(brain.weight)):
        raise ValueError("embedded plasticity graph identity does not match this baseline NativeBrain")


def load_organism_checkpoint(
    path: str | os.PathLike[str],
    *,
    brain: Any,
    damping: Any | None = None,
    decoder: Any | None = None,
    controller: Any | None = None,
    body: Any | None = None,
    world: dict[str, Any] | None = None,
    kernel_binary: str | os.PathLike[str] = _damped.KERNEL_BINARY,
) -> OrganismRestore:
    """Validate every section, then restore all of them into the given destinations.

    Every section present in the file must have a destination and every
    destination must have a section, so a resume can never silently drop a
    component.  The plasticity section is restored into a new
    ``CandidateEligibilityPlasticity`` bound to ``brain`` (returned on the
    result), because ``import_state`` constructs the instance itself.
    """

    source = Path(path)
    scratch_dir = source.parent
    temporaries: list[Path] = []
    try:
        with np.load(source, allow_pickle=False) as saved:
            manifest, arrays = _read_and_check(saved)
        sections = manifest["sections"]
        destinations = {"neural": brain, "damping": damping, "decoder": decoder, "controller": controller,
                        "body": body, "world": world}
        for name, destination in destinations.items():
            if (name in sections) != (destination is not None):
                raise ValueError(f"organism checkpoint section '{name}' and its destination must both be present or both absent")

        # ---- validation, no destination mutation ----------------------------
        neural_file = _write_temporary(scratch_dir, "neural", arrays["neural.checkpoint_npz"], sections["neural"].get("npz_sha256"))
        temporaries.append(neural_file)
        _precheck_neural(brain, sections["neural"], neural_file)
        plasticity_file = None
        if "plasticity" in sections:
            plasticity_file = _write_temporary(scratch_dir, "plasticity", arrays["plasticity.state_npz"],
                                               sections["plasticity"].get("npz_sha256"))
            temporaries.append(plasticity_file)
            _precheck_plasticity(brain, sections["plasticity"], plasticity_file)
        if damping is not None:
            if type(damping) is not _damped.Damping or damping.brain is not brain:
                raise TypeError("damping destination must be a Damping attached to the destination brain")
            _validate_damping_arrays(arrays, sections["damping"], int(brain.n), int(sections["neural"]["cursor"]))
            if sections["damping"]["parameters"] != damping.parameters():
                raise ValueError("damping parameters differ from the checkpoint")
            if sections["damping"]["kernel"] != damping_kernel_identity(kernel_binary):
                raise ValueError("damped kernel identity differs from the checkpoint")
        if decoder is not None:
            from flybrain.neural_runtime import FixedReadoutDecoder
            if type(decoder) is not FixedReadoutDecoder:
                raise TypeError("decoder destination must be a FixedReadoutDecoder")
            _validate_decoder_arrays(arrays, sections["decoder"])
            if sections["decoder"]["readouts"] != _json_safe(decoder.readouts, "decoder readouts"):
                raise ValueError("decoder readout table differs from the checkpoint")
        if controller is not None:
            from flybrain.controller import FastHybridTurningController
            if type(controller) is not FastHybridTurningController:
                raise TypeError("controller destination must be a FastHybridTurningController")
            _validate_controller_arrays(arrays, sections["controller"])
            if sections["controller"]["identity"] != _controller_identity(controller):
                raise ValueError("controller fixed parameters differ from the checkpoint")
        if body is not None:
            import mujoco
            model = getattr(body, "mj_model", None)
            data = getattr(body, "mj_data", None)
            if not isinstance(model, mujoco.MjModel) or not isinstance(data, mujoco.MjData):
                raise TypeError("body destination must expose mj_model and mj_data")
            _validate_body_arrays(arrays, sections["body"])
            if sections["body"]["identity"] != _body_identity(model):
                raise ValueError("compiled body model identity differs from the checkpoint")
        if world is not None:
            if sections["world"]["description"] != _json_safe(world, "world"):
                raise ValueError("world description differs from the checkpoint")

        # ---- mutation, in dependency order ----------------------------------
        restored: list[str] = []
        new_plasticity = None
        if plasticity_file is not None:
            from flybrain.conditioning import CandidateEligibilityPlasticity
            new_plasticity = CandidateEligibilityPlasticity.import_state(brain, plasticity_file)
            restored.append("plasticity")
        load_neural_checkpoint(brain, neural_file)
        restored.append("neural")
        if damping is not None:
            for name in _DAMPING_ARRAYS:
                getattr(damping, name)[:] = arrays[f"damping.{name}"]
            for name in _DAMPING_GAP_ARRAYS:
                setattr(damping, name, np.ascontiguousarray(arrays[f"damping.{name}"]).copy())
            if sections["damping"]["parameters"]["adapt_per_cell"]:
                damping.adapt_b_cell = np.ascontiguousarray(arrays["damping.adapt_b_cell"]).copy()
            damping.v_floor = float(sections["damping"]["parameters"]["v_floor"])
            damping.slow_conductance = float(sections["damping"]["parameters"]["slow_conductance"])
            damping.slow_conductance_max = float(sections["damping"]["parameters"]["slow_conductance_max"])
            damping.ln_trace = np.ascontiguousarray(arrays["damping.ln_trace"]).copy()
            gc_ = np.ascontiguousarray(arrays["damping.graded_cells"], dtype=np.int32)
            if len(gc_):
                damping.set_graded_cells(gc_, float(sections["damping"]["parameters"]["graded_rate"]))
            if sections["damping"]["parameters"]["presyn"]:
                damping.presyn_edge = np.ascontiguousarray(arrays["damping.presyn_edge"]).copy()
                damping.ln_cell = np.ascontiguousarray(arrays["damping.ln_cell"]).copy()
                pr = sections["damping"]["parameters"]
                damping.presyn = {"tau_rise_ms": float(pr["presyn_tau_rise_ms"]), "tau_decay_ms": float(pr["presyn_tau_decay_ms"]),
                                  "f_min": float(pr["presyn_f_min"]), "l_half_hz": float(pr["presyn_l_half_hz"]),
                                  "ln_count": float(damping.ln_cell.sum())}
            damping.slow_fraction = float(sections["damping"]["parameters"]["slow_fraction"])
            damping.tau_slow_ms = float(sections["damping"]["parameters"]["tau_slow_ms"])
            restored.append("damping")
        if decoder is not None:
            decoder.rates = arrays["decoder.rates"].copy()
            restored.append("decoder")
        if controller is not None:
            for name in _CONTROLLER_STATE:
                getattr(controller, name)[:] = arrays[f"controller.{name}"]
            restored.append("controller")
        if body is not None:
            import mujoco
            mujoco.mj_setState(body.mj_model, body.mj_data, arrays["body.integration_state"],
                               mujoco.mjtState.mjSTATE_INTEGRATION)
            mujoco.mj_forward(body.mj_model, body.mj_data)
            restored.append("body")
        if world is not None:
            restored.append("world")
        pending = arrays.get("body.pending_observation")
        return OrganismRestore(metadata=manifest, restored_sections=tuple(restored), plasticity=new_plasticity,
                               pending_observation=None if pending is None else pending.copy())
    finally:
        for temporary in temporaries:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
