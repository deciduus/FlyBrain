"""Fresh-process continuation probe for the whole-organism checkpoint.

Brain protocol (brain runtime, damped full graph, synthetic constant current,
no body): a fixed set of 200 randomly chosen cells plus the ten plasticity
pre-cells receive 15 units of current in 5 ms steps.  After PREFIX_STEPS the
organism (neural state, damping, plasticity, decoder) is saved; the same
process continues SUFFIX_STEPS uninterrupted and records the SHA-256 of every
spike-count vector and of every state array.  A fresh process restores the
checkpoint and repeats the suffix; every hash must match.

Body protocol (FlyGym runtime, when present): a flat-ground fly walks
BODY_PREFIX_STEPS physics steps under a constant CPG drive next to a six-cell
toy NativeBrain with damping, so that one file holds neural, damping, decoder,
controller, body and world sections together.  The uninterrupted branch and a
fresh process each run BODY_SUFFIX_STEPS more steps and every integration
state, controller and toy-brain hash is compared.  Two restore paths are
recorded: feeding the stored pending observation to the first controller step,
and the plain path that reads the observation from the recomputed forward pass.

The helpers here are shared with tests/test_organism_checkpoint*.py so the
test protocol and the recorded probe protocol are the same code.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid
from typing import Any

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SOURCE_ROOT = ROOT / ".runtime" / "brain" / "source"
GRAPH = SOURCE_ROOT / "outputs" / "doom" / "malecns_v1" / "graph.npz"
PINNED_DLL = SOURCE_ROOT / "outputs" / "doom" / "libneural.dll"
BODY_PYTHON = ROOT / ".runtime" / "flygym" / "Scripts" / "python.exe"

NEURAL_STATE_ARRAYS = (
    "v", "g", "refractory", "drive", "previous_drive", "queue",
    "queue_count", "counts", "luminance", "active", "active_flag",
    "nactive", "last",
)
DAMPING_ARRAYS = ("resource", "resource_time", "adapt")
CONTROLLER_ARRAYS = ("phases", "magnitudes", "retraction", "stumbling", "persistence")

# Frozen protocol constants.
SEED = 3
DRIVEN_CELLS = 200
AMPLITUDE = 15.0
STEP_MS = 5.0
PREFIX_STEPS = 20
SUFFIX_STEPS = 20
PLASTIC_EDGES = 10
PLASTICITY_ETA = 0.5
BODY_SIGNAL = (1.0, 1.0)
BODY_PREFIX_STEPS = 400
BODY_SUFFIX_STEPS = 200
BODY_TOY_CURRENT = 30.0
BODY_WORLD = {"arena": "flat_ground", "fly_spawn_xyz_mm": [0.0, 0.0, 0.8], "fly_spawn_quat": [1.0, 0.0, 0.0, 0.0],
              "ground_contact": "TIBIA_TARSUS_ONLY", "landmark": None, "controller_seed": 0}


def digest(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    result = hashlib.sha256()
    result.update(array.dtype.str.encode("ascii"))
    result.update(json.dumps(list(array.shape), separators=(",", ":")).encode("ascii"))
    result.update(array.tobytes(order="C"))
    return result.hexdigest()


def file_sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def kernel_matches_source(binary: Path) -> bool:
    """True when the damped kernel binary's build record binds it to the checked-in source."""

    from flybrain.damped import KERNEL_SOURCE

    record_path = binary.with_suffix(".dll.json")
    if not binary.is_file() or not record_path.is_file():
        return False
    record = json.loads(record_path.read_text(encoding="utf-8"))
    return (record.get("kernel_source_sha256") == file_sha256(KERNEL_SOURCE)
            and record.get("binary_sha256") == file_sha256(binary))


def default_kernel() -> Path:
    from flybrain.damped import KERNEL_BINARY

    override = os.environ.get("FLYBRAIN_DAMPED_KERNEL")
    return Path(override).resolve() if override else Path(KERNEL_BINARY).resolve()


def loaded_kernel_path() -> Path | None:
    """Path of the damped kernel DLL already loaded by flybrain.damped in this process, if any."""

    import ctypes
    from ctypes import wintypes

    import flybrain.damped as damped

    function = getattr(damped, "_library", None)
    if function is None:
        return None
    kernel32 = ctypes.windll.kernel32
    address = ctypes.cast(function, ctypes.c_void_p).value
    handle = wintypes.HMODULE()
    flags = 0x00000004 | 0x00000002  # GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | UNCHANGED_REFCOUNT
    if not kernel32.GetModuleHandleExW(flags, ctypes.c_void_p(address), ctypes.byref(handle)):
        raise OSError("could not resolve the loaded damped kernel module")
    buffer = ctypes.create_unicode_buffer(32768)
    length = kernel32.GetModuleFileNameW(handle, buffer, len(buffer))
    if not length:
        raise OSError("could not read the loaded damped kernel path")
    return Path(buffer.value).resolve()


def ensure_kernel(kernel: Path) -> None:
    """Load ``kernel`` through flybrain.damped, refusing to run against a different already-loaded binary."""

    import flybrain.damped as damped

    loaded = loaded_kernel_path()
    if loaded is not None and loaded != Path(kernel).resolve():
        raise RuntimeError(f"a different damped kernel is already loaded in this process: {loaded}")
    damped.load_kernel(Path(kernel).resolve())


def child_environment(kernel: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT) + os.pathsep + str(SOURCE_ROOT) + os.pathsep + env.get("PYTHONPATH", "")
    env["DOOM_KERNEL_PATH"] = str(PINNED_DLL.resolve())
    env["FLYBRAIN_DAMPED_KERNEL"] = str(kernel)
    return env


def toy_graph(directory: Path) -> Path:
    """The six-cell graph used by tests/test_neural_checkpoint.py: one driven source, delayed targets."""

    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "toy.npz"
    np.savez(
        path,
        ptr=np.array([0, 2, 2, 2, 2, 2, 2], dtype=np.int64),
        post=np.array([1, 2], dtype=np.int32),
        weight=np.array([20.0, -20.0], dtype=np.float32),
        ids=np.arange(6, dtype=np.int64),
        retina=np.empty(0, dtype=np.int32),
        uv=np.empty((0, 2), dtype=np.float32),
        lamina=np.array([0], dtype=np.int32),
        sugar=np.empty(0, dtype=np.int32),
        superclass=np.array(["test"] * 6),
    )
    return path


def load_native_brain_class():
    from flybrain.brain_probe import import_native_brain

    return import_native_brain(SOURCE_ROOT, PINNED_DLL)


# --------------------------------------------------------------------------- #
# Brain protocol                                                                #
# --------------------------------------------------------------------------- #

def make_organism(graph: Path, kernel: Path) -> dict[str, Any]:
    """Fresh damped brain, ten-edge candidate plasticity and a four-readout decoder."""

    import flybrain.damped as damped
    from flybrain.conditioning import CandidateEligibilityPlasticity
    from flybrain.neural_runtime import FixedReadoutDecoder

    ensure_kernel(kernel)
    native = load_native_brain_class()
    brain = native(str(graph))
    damping = damped.Damping(brain)
    edges = np.arange(PLASTIC_EDGES, dtype=np.int64)
    pres = (np.searchsorted(brain.ptr, edges, side="right") - 1).astype(np.int64)
    teacher = int(brain.post[0])
    plasticity = CandidateEligibilityPlasticity(brain, edges, pres, teacher, eta=PLASTICITY_ETA)
    readouts = [{"index": int(index), "type": "DNp20", "side": "L" if position % 2 else "R"}
                for position, index in enumerate(np.unique(pres)[:4])]
    decoder = FixedReadoutDecoder(readouts)
    return {"brain": brain, "damping": damping, "plasticity": plasticity, "decoder": decoder}


def stimulus(organism: dict[str, Any]) -> np.ndarray:
    brain = organism["brain"]
    rng = np.random.default_rng(SEED)
    chosen = rng.choice(int(brain.n), DRIVEN_CELLS, replace=False)
    current = np.zeros(int(brain.n), dtype=np.float32)
    current[chosen] = AMPLITUDE
    current[organism["plasticity"].pre_kc_indices] = AMPLITUDE
    return current


def step_organism(organism: dict[str, Any], current: np.ndarray) -> np.ndarray:
    counts, _ = organism["damping"].step_with_current(current, STEP_MS)
    organism["plasticity"].update(counts, STEP_MS)
    organism["decoder"].decode(counts, STEP_MS / 1000.0)
    return counts


def organism_digests(organism: dict[str, Any]) -> dict[str, str]:
    brain = organism["brain"]
    damping = organism["damping"]
    plasticity = organism["plasticity"]
    result = {f"neural.{name}": digest(getattr(brain, name)) for name in NEURAL_STATE_ARRAYS}
    result["neural.cursor"] = digest(np.asarray([brain.cursor], dtype=np.int64))
    result["neural.sim_ms"] = digest(np.asarray([brain.sim_ms], dtype=np.float64))
    result["neural.total_spikes"] = digest(np.asarray([brain.total_spikes], dtype=np.int64))
    result["neural.weight"] = digest(brain.weight)
    for name in DAMPING_ARRAYS:
        result[f"damping.{name}"] = digest(getattr(damping, name))
    result["plasticity.current_weights"] = digest(plasticity.current_weights)
    result["plasticity.base_weights"] = digest(plasticity.base_weights)
    result["plasticity.trace"] = digest(plasticity.trace)
    result["plasticity.counters"] = digest(np.asarray([plasticity.elapsed_ms, plasticity.update_count,
                                                       plasticity.teacher_spikes_observed], dtype=np.float64))
    result["decoder.rates"] = digest(organism["decoder"].rates)
    return result


def run_suffix(organism: dict[str, Any], current: np.ndarray, steps: int) -> list[dict[str, Any]]:
    records = []
    for _ in range(steps):
        counts = step_organism(organism, current)
        records.append({"counts_sha256": digest(counts), "counts_total": int(counts.sum()),
                        "sim_ms": float(organism["brain"].sim_ms),
                        "state_sha256": hashlib.sha256(json.dumps(organism_digests(organism), sort_keys=True).encode()).hexdigest()})
    return records


def brain_artifacts(kernel: Path) -> dict[str, Any]:
    from flybrain.organism_checkpoint import damping_kernel_identity

    return {
        "engine_py": file_sha256(SOURCE_ROOT / "doom" / "engine.py"),
        "native_py": file_sha256(SOURCE_ROOT / "doom" / "native.py"),
        "kernel_cpp": file_sha256(SOURCE_ROOT / "doom" / "kernel.cpp"),
        "pinned_dll": file_sha256(PINNED_DLL),
        "damped_kernel": damping_kernel_identity(kernel),
        "damped_kernel_path": str(kernel),
        "neural_checkpoint_py": file_sha256(ROOT / "flybrain" / "neural_checkpoint.py"),
        "organism_checkpoint_py": file_sha256(ROOT / "flybrain" / "organism_checkpoint.py"),
        "conditioning_py": file_sha256(ROOT / "flybrain" / "conditioning.py"),
        "damped_py": file_sha256(ROOT / "flybrain" / "damped.py"),
        "probe_py": file_sha256(Path(__file__).resolve()),
    }


def brain_child(mode: str, graph: Path, kernel: Path, checkpoint: Path, record: Path,
                reference: Path | None) -> dict[str, Any]:
    from flybrain.organism_checkpoint import load_organism_checkpoint, read_manifest, save_organism_checkpoint

    organism = make_organism(graph, kernel)
    brain = organism["brain"]
    current = stimulus(organism)
    common = {
        "pid": os.getpid(),
        "graph": str(graph),
        "graph_summary": {"neurons": int(brain.n), "edges": int(len(brain.post)), "retina": int(len(brain.retina))},
        "protocol": {"seed": SEED, "driven_cells": DRIVEN_CELLS, "amplitude": AMPLITUDE, "step_ms": STEP_MS,
                     "prefix_steps": PREFIX_STEPS, "suffix_steps": SUFFIX_STEPS, "plastic_edges": PLASTIC_EDGES,
                     "plasticity_eta": PLASTICITY_ETA, "current_sha256": digest(current),
                     "damping_parameters": organism["damping"].parameters()},
        "artifact_hashes": brain_artifacts(kernel),
    }
    if mode == "capture":
        for _ in range(PREFIX_STEPS):
            step_organism(organism, current)
        pending_slots = int(np.count_nonzero(brain.queue_count))
        if pending_slots <= 0:
            raise RuntimeError("fixed prefix left no pending delayed events")
        at_save = organism_digests(organism)
        save_organism_checkpoint(checkpoint, brain=brain, damping=organism["damping"], plasticity=organism["plasticity"],
                                 decoder=organism["decoder"], kernel_binary=kernel,
                                 note="probe_organism_persistence brain capture")
        manifest = read_manifest(checkpoint)
        suffix = run_suffix(organism, current, SUFFIX_STEPS)
        payload = {**common, "mode": "capture", "pending_queue_slots": pending_slots,
                   "checkpoint": str(checkpoint), "checkpoint_sha256": file_sha256(checkpoint),
                   "manifest_sections": manifest["present_sections"], "organism_sha256": manifest["organism_sha256"],
                   "clock_at_save": manifest["clock"],
                   "plasticity_at_save": {key: manifest["sections"]["plasticity"][key] for key in
                                          ("changed_edge_count", "teacher_spikes_observed", "update_count")},
                   "damping_at_save": {"depressed_cells": int(np.count_nonzero(organism["damping"].resource < 1.0)),
                                       "min_resource": float(organism["damping"].resource.min())},
                   "state_at_save": at_save, "suffix": suffix, "final_state": organism_digests(organism)}
        record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload
    if mode != "resume" or reference is None:
        raise ValueError("resume child requires a capture reference")
    reference_data = json.loads(reference.read_text(encoding="utf-8"))
    result = load_organism_checkpoint(checkpoint, brain=brain, damping=organism["damping"], decoder=organism["decoder"],
                                      kernel_binary=kernel)
    organism["plasticity"] = result.plasticity
    restored = organism_digests(organism)
    if restored != reference_data["state_at_save"]:
        raise AssertionError("restored state differs from the state at save time")
    suffix = run_suffix(organism, current, SUFFIX_STEPS)
    if suffix != reference_data["suffix"]:
        raise AssertionError("restored suffix differs from the uninterrupted run")
    final = organism_digests(organism)
    if final != reference_data["final_state"]:
        raise AssertionError("restored final state differs from the uninterrupted run")
    payload = {**common, "mode": "resume", "exact_suffix_match": True, "restored_sections": list(result.restored_sections),
               "state_after_restore": restored, "suffix": suffix, "final_state": final}
    record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


# --------------------------------------------------------------------------- #
# Body protocol (FlyGym runtime)                                                #
# --------------------------------------------------------------------------- #

def make_body() -> dict[str, Any]:
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flygym import Simulation
    from flygym.anatomy import ContactBodiesPreset
    from flygym.compose import FlatGroundWorld
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly

    fly = make_locomotion_fly(name="organism_fly", add_adhesion=True, colorize=False)
    world = FlatGroundWorld()
    world.add_fly(fly, BODY_WORLD["fly_spawn_xyz_mm"], Rotation3D("quat", BODY_WORLD["fly_spawn_quat"]),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY, add_ground_contact_sensors=False)
    sim = Simulation(world)
    preprogrammed = PreprogrammedSteps()
    controller = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=preprogrammed)
    reader = FastObservationReader(sim, fly)
    reader.apply(preprogrammed.default_pose, np.ones(6, dtype=bool))
    sim.warmup()
    controller.reset(seed=BODY_WORLD["controller_seed"])
    return {"sim": sim, "controller": controller, "reader": reader}


def make_toy_organism(directory: Path, kernel: Path) -> dict[str, Any]:
    """Six-cell damped NativeBrain and a one-readout decoder for the body-side file."""

    import flybrain.damped as damped
    from flybrain.neural_runtime import FixedReadoutDecoder

    ensure_kernel(kernel)
    native = load_native_brain_class()
    brain = native(str(toy_graph(directory)))
    damping = damped.Damping(brain)
    decoder = FixedReadoutDecoder([{"index": 1, "type": "DNp20", "side": "R"}])
    return {"brain": brain, "damping": damping, "decoder": decoder}


def toy_current(brain: Any) -> np.ndarray:
    current = np.zeros(int(brain.n), dtype=np.float32)
    current[0] = BODY_TOY_CURRENT
    return current


def body_state_vector(sim: Any) -> np.ndarray:
    import mujoco

    size = mujoco.mj_stateSize(sim.mj_model, mujoco.mjtState.mjSTATE_INTEGRATION)
    state = np.empty(size, dtype=np.float64)
    mujoco.mj_getState(sim.mj_model, sim.mj_data, state, mujoco.mjtState.mjSTATE_INTEGRATION)
    return state


def embodied_digests(body: dict[str, Any], toy: dict[str, Any]) -> dict[str, str]:
    brain = toy["brain"]
    result = {"body.integration_state": digest(body_state_vector(body["sim"])),
              "body.time": digest(np.asarray([body["sim"].mj_data.time], dtype=np.float64))}
    for name in CONTROLLER_ARRAYS:
        result[f"controller.{name}"] = digest(getattr(body["controller"], name))
    for name in NEURAL_STATE_ARRAYS:
        result[f"neural.{name}"] = digest(getattr(brain, name))
    result["neural.clock"] = digest(np.asarray([brain.cursor, brain.total_spikes], dtype=np.int64))
    result["neural.sim_ms"] = digest(np.asarray([brain.sim_ms], dtype=np.float64))
    for name in DAMPING_ARRAYS:
        result[f"damping.{name}"] = digest(getattr(toy["damping"], name))
    result["decoder.rates"] = digest(toy["decoder"].rates)
    return result


def observation_tuple(reader: Any) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    thorax_z, tarsus5_z, forces, heading = reader.read()
    return float(thorax_z), tarsus5_z.copy(), forces.copy(), heading.copy()


def step_embodied(body: dict[str, Any], toy: dict[str, Any], signal: np.ndarray,
                  observation: tuple | None = None) -> tuple:
    """One 0.1 ms physics step and one 0.1 ms toy-brain step, in the runtime's order (read, control, apply, step)."""

    if observation is None:
        observation = observation_tuple(body["reader"])
    joint_angles, adhesion = body["controller"].step(signal, *observation)
    body["reader"].apply(joint_angles, adhesion)
    body["sim"].step()
    counts, _ = toy["damping"].step_with_current(toy_current(toy["brain"]), 0.1)
    toy["decoder"].decode(counts, 0.0001)
    return observation


def run_embodied_suffix(body: dict[str, Any], toy: dict[str, Any], steps: int,
                        first_observation: tuple | None = None) -> tuple[list[dict[str, str]], tuple]:
    signal = np.asarray(BODY_SIGNAL, dtype=np.float64)
    records = []
    first = None
    for index in range(steps):
        used = step_embodied(body, toy, signal, first_observation if index == 0 else None)
        if index == 0:
            first = used
        records.append(embodied_digests(body, toy))
    return records, first


def observation_difference(left: tuple, right: tuple) -> dict[str, Any]:
    names = ("thorax_z", "tarsus5_z", "contact_forces", "heading")
    return {name: {"exact": bool(np.array_equal(np.asarray(a), np.asarray(b))),
                   "max_abs_difference": float(np.max(np.abs(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64))))}
            for name, a, b in zip(names, left, right)}


def body_child(mode: str, kernel: Path, checkpoint: Path, record: Path, reference: Path | None) -> dict[str, Any]:
    import mujoco
    from flybrain.organism_checkpoint import (load_organism_checkpoint, read_manifest, save_organism_checkpoint,
                                              unpack_pending_observation)

    scratch = checkpoint.parent
    body = make_body()
    toy = make_toy_organism(scratch, kernel)
    signal = np.asarray(BODY_SIGNAL, dtype=np.float64)
    common = {"pid": os.getpid(), "mujoco_version": str(mujoco.__version__),
              "protocol": {"signal": list(BODY_SIGNAL), "prefix_steps": BODY_PREFIX_STEPS, "suffix_steps": BODY_SUFFIX_STEPS,
                           "timestep_s": float(body["sim"].timestep), "world": BODY_WORLD,
                           "toy_brain_cells": int(toy["brain"].n), "toy_current": BODY_TOY_CURRENT},
              "artifact_hashes": {"controller_py": file_sha256(ROOT / "flybrain" / "controller.py"),
                                  "organism_checkpoint_py": file_sha256(ROOT / "flybrain" / "organism_checkpoint.py"),
                                  "probe_py": file_sha256(Path(__file__).resolve()),
                                  "damped_kernel_path": str(kernel)}}
    if mode == "body-capture":
        for _ in range(BODY_PREFIX_STEPS):
            step_embodied(body, toy, signal)
        at_save = embodied_digests(body, toy)
        save_organism_checkpoint(checkpoint, brain=toy["brain"], damping=toy["damping"], decoder=toy["decoder"],
                                 controller=body["controller"], body=body["sim"], reader=body["reader"],
                                 world=BODY_WORLD, kernel_binary=kernel, note="probe_organism_persistence body capture")
        manifest = read_manifest(checkpoint)
        suffix, first_observation = run_embodied_suffix(body, toy, BODY_SUFFIX_STEPS)
        payload = {**common, "mode": "body-capture", "checkpoint": str(checkpoint),
                   "checkpoint_sha256": file_sha256(checkpoint), "manifest_sections": manifest["present_sections"],
                   "organism_sha256": manifest["organism_sha256"], "clock_at_save": manifest["clock"],
                   "ncon_at_save": manifest["sections"]["body"]["ncon_at_capture"],
                   "state_at_save": at_save,
                   "first_suffix_observation": [float(first_observation[0]), first_observation[1].tolist(),
                                                first_observation[2].tolist(), first_observation[3].tolist()],
                   "suffix": suffix, "final_state": embodied_digests(body, toy)}
        record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload
    if mode not in {"body-resume-pending", "body-resume-plain"} or reference is None:
        raise ValueError("body resume child requires a capture reference")
    reference_data = json.loads(reference.read_text(encoding="utf-8"))
    result = load_organism_checkpoint(checkpoint, brain=toy["brain"], damping=toy["damping"], decoder=toy["decoder"],
                                      controller=body["controller"], body=body["sim"], world=BODY_WORLD, kernel_binary=kernel)
    restored = embodied_digests(body, toy)
    if restored != reference_data["state_at_save"]:
        raise AssertionError("restored embodied state differs from the state at save time")
    reference_observation = reference_data["first_suffix_observation"]
    reference_tuple = (float(reference_observation[0]), np.asarray(reference_observation[1]),
                       np.asarray(reference_observation[2]), np.asarray(reference_observation[3]))
    if mode == "body-resume-pending":
        if result.pending_observation is None:
            raise AssertionError("checkpoint carries no pending observation")
        first = unpack_pending_observation(result.pending_observation)
    else:
        first = None
    suffix, used_first = run_embodied_suffix(body, toy, BODY_SUFFIX_STEPS, first)
    difference = observation_difference(reference_tuple, used_first)
    mismatches = [index for index, (left, right) in enumerate(zip(reference_data["suffix"], suffix)) if left != right]
    final = embodied_digests(body, toy)
    payload = {**common, "mode": mode, "restored_sections": list(result.restored_sections),
               "state_after_restore_matches_save": True,
               "first_observation_difference": difference,
               "first_observation_exact": all(item["exact"] for item in difference.values()),
               "exact_suffix_match": not mismatches, "first_mismatching_suffix_step": mismatches[0] if mismatches else None,
               "mismatching_suffix_steps": len(mismatches),
               "final_state_matches": final == reference_data["final_state"],
               "suffix": suffix, "final_state": final}
    record.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


# --------------------------------------------------------------------------- #
# Parent                                                                        #
# --------------------------------------------------------------------------- #

def _spawn(python: Path, env: dict[str, str], arguments: list[str], label: str) -> None:
    completed = subprocess.run([str(python), str(Path(__file__).resolve()), *arguments],
                               env=env, capture_output=True, text=True, check=False, cwd=str(ROOT))
    if completed.returncode:
        raise RuntimeError(f"{label} child failed ({completed.returncode}): {completed.stderr[-4000:]}")


def run(args: argparse.Namespace) -> dict[str, Any]:
    graph = Path(args.graph).resolve() if args.graph else GRAPH
    kernel = Path(args.damped_kernel).resolve() if args.damped_kernel else default_kernel()
    if not graph.is_file():
        raise FileNotFoundError(f"graph not found: {graph}")
    if not kernel_matches_source(kernel):
        raise RuntimeError(f"damped kernel binary is not bound to flybrain/native/kernel_damped.cpp: {kernel}")
    if args.output:
        run_dir = Path(args.output).resolve()
        if run_dir.exists():
            raise FileExistsError(f"output run directory already exists: {run_dir}")
    else:
        run_dir = ROOT / "outputs" / "organism-persistence" / (
            datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    run_dir.mkdir(parents=True, exist_ok=False)
    env = child_environment(kernel)
    result_path = run_dir / "result.json"
    failure_path = run_dir / "failure.json"
    result: dict[str, Any] = {"status": "pass", "fresh_process": True, "parent_pid": os.getpid(), "run_dir": str(run_dir),
                              "graph": str(graph), "damped_kernel": str(kernel)}
    try:
        checkpoint = run_dir / "organism.npz"
        capture_record = run_dir / "capture.json"
        resume_record = run_dir / "resume.json"
        _spawn(Path(sys.executable), env, ["--child", "capture", "--graph", str(graph), "--damped-kernel", str(kernel),
                                           "--checkpoint", str(checkpoint), "--record", str(capture_record)], "brain capture")
        _spawn(Path(sys.executable), env, ["--child", "resume", "--graph", str(graph), "--damped-kernel", str(kernel),
                                           "--checkpoint", str(checkpoint), "--record", str(resume_record),
                                           "--reference", str(capture_record)], "brain resume")
        capture = json.loads(capture_record.read_text(encoding="utf-8"))
        resume = json.loads(resume_record.read_text(encoding="utf-8"))
        if len({os.getpid(), int(capture["pid"]), int(resume["pid"])}) != 3:
            raise AssertionError("parent, capture and resume processes were not distinct")
        for key in ("artifact_hashes", "graph_summary", "protocol"):
            if capture[key] != resume[key]:
                raise AssertionError(f"capture and resume {key} differ")
        if not resume.get("exact_suffix_match") or resume["final_state"] != capture["final_state"]:
            raise AssertionError("brain resume did not match")
        result["brain"] = {"capture": capture, "resume": resume, "checkpoint_path": str(checkpoint),
                           "checkpoint_file_sha256": file_sha256(checkpoint)}

        body_python = Path(args.body_python).resolve() if args.body_python else BODY_PYTHON
        if not body_python.is_file() or args.skip_body:
            result["body"] = {"status": "skipped", "reason": f"body runtime python not found: {body_python}"}
        else:
            body_checkpoint = run_dir / "embodied.npz"
            body_capture_record = run_dir / "body-capture.json"
            _spawn(body_python, env, ["--child", "body-capture", "--damped-kernel", str(kernel),
                                      "--checkpoint", str(body_checkpoint), "--record", str(body_capture_record)], "body capture")
            body_result: dict[str, Any] = {"status": "recorded", "checkpoint_path": str(body_checkpoint),
                                           "checkpoint_file_sha256": file_sha256(body_checkpoint),
                                           "capture": json.loads(body_capture_record.read_text(encoding="utf-8"))}
            for mode in ("body-resume-pending", "body-resume-plain"):
                record = run_dir / f"{mode}.json"
                _spawn(body_python, env, ["--child", mode, "--damped-kernel", str(kernel), "--checkpoint", str(body_checkpoint),
                                          "--record", str(record), "--reference", str(body_capture_record)], mode)
                payload = json.loads(record.read_text(encoding="utf-8"))
                if len({os.getpid(), int(body_result["capture"]["pid"]), int(payload["pid"])}) != 3:
                    raise AssertionError("parent, body capture and body resume processes were not distinct")
                body_result[mode] = payload
            if not body_result["body-resume-pending"]["exact_suffix_match"]:
                raise AssertionError("body resume with the pending observation did not match the uninterrupted run")
            result["body"] = body_result
        result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result
    except Exception as error:
        failure_path.write_text(json.dumps({"status": "failed", "parent_pid": os.getpid(), "error": str(error)},
                                           indent=2) + "\n", encoding="utf-8")
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", default=None)
    parser.add_argument("--damped-kernel", default=None, help="Damped kernel binary bound to the checked-in source")
    parser.add_argument("--body-python", default=None)
    parser.add_argument("--skip-body", action="store_true")
    parser.add_argument("--output", default=None, help="New immutable run directory; default creates a timestamped directory")
    parser.add_argument("--child", nargs="?", choices=("capture", "resume", "body-capture", "body-resume-pending", "body-resume-plain"),
                        default=None)
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--record", default=None)
    parser.add_argument("--reference", default=None)
    args = parser.parse_args()
    if args.child:
        if not args.checkpoint or not args.record:
            parser.error("child mode requires --checkpoint and --record")
        kernel = Path(args.damped_kernel).resolve() if args.damped_kernel else default_kernel()
        reference = Path(args.reference) if args.reference else None
        if args.child.startswith("body"):
            result = body_child(args.child, kernel, Path(args.checkpoint), Path(args.record), reference)
        else:
            graph = Path(args.graph).resolve() if args.graph else GRAPH
            result = brain_child(args.child, graph, kernel, Path(args.checkpoint), Path(args.record), reference)
        print(json.dumps({key: value for key, value in result.items() if key in ("mode", "pid", "exact_suffix_match")}))
        return 0
    result = run(args)
    summary = {"status": result["status"], "run_dir": result["run_dir"],
               "brain_exact": result["brain"]["resume"]["exact_suffix_match"],
               "body": {key: value.get("exact_suffix_match") for key, value in result["body"].items()
                        if isinstance(value, dict) and "exact_suffix_match" in value} if result["body"].get("status") != "skipped"
               else result["body"]}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
