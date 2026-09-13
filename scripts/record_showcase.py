"""Record one short embodied clip of the calibration comparator of 2026-09-13.

Three stages, each explicit about the process it runs in:

  prepare  (brain venv, needs pyarrow)  exports the annotation-derived index
           arrays that the run needs: antennal ORN receptor index columns,
           Kenyon cell and readout indices, the eLN edge sets, gap-junction
           pairs and slow-inhibition edges of the current best configuration,
           and the body-afferent annotation columns.  It reuses the rule
           functions of scripts/probe_olfactory_route.py; no rule is
           re-implemented here.
  run      (flygym venv)  ONE process hosting the full 166,700-neuron damped
           graph, the FlyGym/MuJoCo body, the existing gait controller, the
           existing declared neural-to-gait readout adapter, the odor world
           (one cVA source, measured ORN transduction at the two funiculi)
           and the body-afferent interface.  Records one row per 5 ms bin.
  render   (flygym venv)  composes the recorded frames and traces into an MP4
           (GIF fallback) with captions and the comparator footer.

No learning rule, no steering, no behavioral shortcut: the body drive is the
existing FixedReadoutDecoder output; odor and afferent currents are the
declared doors' outputs; the brain is the configuration of
benchmarks/olfactory-route-measured-slow.json.  Everything is recorded under
the ignored outputs/showcase/<timestamp>/ directory.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SCHEMA = "flybrain.showcase.v1"
COMPARATOR_PLAN = ROOT / "benchmarks/olfactory-route-measured-slow.json"
GRAPH = ROOT / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz"
PINNED_DLL = ROOT / ".runtime/brain/source/outputs/doom/libneural.dll"
ANNOTATIONS = ROOT / ".runtime/brain/data/annotations.feather"
NEUROTRANSMITTERS = ROOT / ".runtime/brain/data/neurotransmitters.feather"
OUTPUT_ROOT = ROOT / "outputs/showcase"

BIN_MS = 5.0                     # neural bin, the comparator's own step
OBSERVATION_BINS = 4             # existing adapter decodes every 20 ms (neural_runtime.OBSERVATION_INTERVAL_MS)
FRAME_EVERY_BINS = 8             # 40 ms per rendered frame: 25 frames per simulated second
CAMERA_RESOLUTION = (480, 640)   # (height, width), as the live body service
ODORANT = "cis_vaccenyl_acetate"
ORN_TYPE = "ORN_DA1"
READOUT_TYPES = ("MBON11", "PPL101")
KC_PREFIX = "KC"
FOOTER = ("Calibration comparator of 2026-09-13 (benchmarks/olfactory-route-measured-slow.json). "
          "Not a validated fly. No learning, no steering.")

# Declared showcase world: one cVA source in still air, steady plume.  The
# emission rate is the concentration scale the measured-transduction probe
# already needed (77.5 units for a 68 Hz peak at 1 mm); the diffusivity and
# radius are the odor-world plan's declared placeholders.  These are declared
# showcase parameters in the plume's arbitrary unit, not measurements.
ODOR_SOURCE = {"id": "cva_showcase", "odorant": ODORANT, "center_xyz_mm": [6.0, 3.0, 1.5],
               "emission_rate": 77.5, "diffusivity_mm2_s": 5.0, "source_radius_mm": 0.75, "enabled": True}
FLY_SPAWN_XYZ_MM = [0.0, 0.0, 0.8]
FLY_SPAWN_QUAT = [1.0, 0.0, 0.0, 0.0]
CONTROLLER_SEED = 0


# ---------------------------------------------------------------------------
# Pure helpers (unit-tested in tests/test_record_showcase.py)
# ---------------------------------------------------------------------------

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def responder_fraction(kc_counts: np.ndarray, window_bins: int) -> np.ndarray:
    """Fraction of Kenyon cells with at least one spike per non-overlapping window.

    kc_counts: (bins, cells) integer spike counts.  Returns one value per whole
    window; a trailing partial window is ignored.
    """
    counts = np.asarray(kc_counts)
    if counts.ndim != 2 or window_bins < 1:
        raise ValueError("kc_counts must be (bins, cells) and window_bins positive")
    whole = (counts.shape[0] // window_bins) * window_bins
    if whole == 0:
        return np.zeros(0, dtype=np.float64)
    grouped = counts[:whole].reshape(-1, window_bins, counts.shape[1]).sum(axis=1)
    return (grouped > 0).mean(axis=1)


def trace_points(values: np.ndarray, upto: int, box: tuple[int, int, int, int], total_bins: int,
                 y_max: float) -> list[tuple[float, float]]:
    """Pixel polyline for values[:upto] on a fixed 0..total_bins x-axis inside box (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    if total_bins < 1 or x1 <= x0 or y1 <= y0:
        raise ValueError("box and total_bins must be positive")
    series = np.asarray(values[:upto], dtype=np.float64)
    if series.size == 0:
        return []
    scale = 1.0 if y_max <= 0 else y_max
    xs = x0 + (x1 - x0) * np.arange(series.size) / max(total_bins - 1, 1)
    ys = y1 - (y1 - y0) * np.clip(series / scale, 0.0, 1.0)
    return [(float(x), float(y)) for x, y in zip(xs, ys)]


def heading_from_xmat(xmat: np.ndarray) -> float:
    """Yaw of the thorax frame's x axis in the world plane (as flybrain.runtime._heading)."""
    rotation = np.asarray(xmat, dtype=np.float64).reshape(3, 3)
    return math.atan2(float(rotation[1, 0]), float(rotation[0, 0]))


# ---------------------------------------------------------------------------
# prepare: annotation-derived indices (brain venv)
# ---------------------------------------------------------------------------

def prepare(run_dir: Path) -> Path:
    import pyarrow.feather as feather
    from scripts.probe_olfactory_route import (electrical_eln_to_eln_edges, electrical_eln_to_pn_edges,
                                               gap_junction_pairs, load_annotations, slow_inhibition_edges)

    plan = json.loads(COMPARATOR_PLAN.read_text(encoding="utf-8"))
    with np.load(GRAPH) as graph:
        ids = np.asarray(graph["ids"]); ptr = np.asarray(graph["ptr"]); post = np.asarray(graph["post"])
    types, soma_sides, classes = load_annotations(ROOT, ids)
    frame = feather.read_table(ANNOTATIONS).to_pandas().set_index("bodyId").reindex(ids)
    column = lambda name, fill="": frame[name].fillna(fill).astype(str).to_numpy().astype(str)  # noqa: E731
    zero_edges = electrical_eln_to_pn_edges(ROOT, ids, ptr, post, classes)
    eln_eln_edges = electrical_eln_to_eln_edges(ROOT, ids, ptr, post, classes)
    gap_src, gap_dst, gap_coef = gap_junction_pairs(ROOT, ids, ptr, post, classes, plan["gap_coupling"])
    slow_edges = slow_inhibition_edges(ROOT, ids, ptr, post, classes) if plan.get("slow_inhibition") else np.zeros(0, dtype=np.int64)
    kc = np.flatnonzero(np.char.startswith(types.astype(str), KC_PREFIX)).astype(np.int64)
    readouts = {}
    for name in READOUT_TYPES:
        for index in np.flatnonzero(types == name):
            readouts[f"{name}_{soma_sides[index] or 'unknown'}"] = int(index)
    if len(readouts) != 2 * len(READOUT_TYPES):
        raise ValueError("expected one left and one right cell per readout type")
    run_dir.mkdir(parents=True, exist_ok=False)
    path = run_dir / "indices.npz"
    np.savez_compressed(
        path, ids=ids, kc=kc, readout_names=np.asarray(list(readouts)), readout_indices=np.asarray(list(readouts.values()), dtype=np.int64),
        zero_edges=zero_edges.astype(np.int64), eln_eln_edges=eln_eln_edges.astype(np.int64), slow_edges=slow_edges.astype(np.int64),
        gap_src=gap_src.astype(np.int64), gap_dst=gap_dst.astype(np.int64), gap_coef=gap_coef.astype(np.float64),
        ann_type=column("type"), ann_root_side=column("rootSide", "unknown"), ann_entry_nerve=column("entryNerve"),
        ann_class=column("class"), ann_subclass=column("subclass"), ann_soma_side=column("somaSide"))
    record = {"schema": SCHEMA + ".prepare", "process": "brain venv (pyarrow annotations)", "python": sys.executable,
              "recorded_utc": datetime.now(UTC).isoformat(), "comparator_plan": str(COMPARATOR_PLAN.relative_to(ROOT)),
              "kc_cells": int(len(kc)), "readouts": {k: int(ids[v]) for k, v in readouts.items()},
              "zeroed_eln_to_pn_edges": int(len(zero_edges)), "eln_to_eln_edges": int(len(eln_eln_edges)),
              "gap_pairs": int(len(gap_src)), "slow_inhibition_edges": int(len(slow_edges)), "indices_sha256": file_sha256(path),
              "source_sha256": {p: file_sha256(ROOT / p) for p in ("scripts/probe_olfactory_route.py", "scripts/record_showcase.py")},
              "data_sha256": {"graph": file_sha256(GRAPH), "annotations": file_sha256(ANNOTATIONS), "neurotransmitters": file_sha256(NEUROTRANSMITTERS)}}
    write_json(run_dir / "prepare.json", record)
    print(json.dumps({"stage": "prepare", "run_dir": str(run_dir), "kc": len(kc), "gap_pairs": len(gap_src), "slow_edges": len(slow_edges)}), flush=True)
    return run_dir


# ---------------------------------------------------------------------------
# run: one process with brain, body, odor world and afferents (flygym venv)
# ---------------------------------------------------------------------------

def build_brain(indices: Any, plan: dict) -> tuple[Any, Any]:
    os.environ["DOOM_KERNEL_PATH"] = str(PINNED_DLL.resolve())
    source = str((ROOT / ".runtime/brain/source").resolve())
    if source not in sys.path:
        sys.path.insert(0, source)
    from doom.native import NativeBrain
    from flybrain.damped import Damping

    brain = NativeBrain(str(GRAPH))
    if not np.array_equal(np.asarray(brain.ids), indices["ids"]):
        raise RuntimeError("indices.npz was prepared for a different graph")
    brain.weight[indices["zero_edges"]] = np.float32(plan["edge_rule"]["weight"])
    brain.weight[indices["eln_eln_edges"]] = np.float32(plan["eln_to_eln_weight"])
    damping = Damping(brain, **plan["damping"])
    damping.set_gap_junctions(indices["gap_src"], indices["gap_dst"], indices["gap_coef"])
    slow = plan.get("slow_inhibition")
    if slow is not None:
        if not len(indices["slow_edges"]):
            raise RuntimeError("plan declares slow inhibition but indices.npz carries no slow edges")
        damping.set_slow_inhibition(indices["slow_edges"], float(slow["fraction"]), float(slow["tau_ms"]))
    return brain, damping


def build_body() -> dict[str, Any]:
    import mujoco
    from flybrain.body_afferents import FlyGymBodyAfferentReader
    from flybrain.controller import FastHybridTurningController, FastObservationReader
    from flygym import Simulation
    from flygym.anatomy import ContactBodiesPreset
    from flygym.compose import FlatGroundWorld
    from flygym.utils.mjcf import GEOM_TYPES
    from flygym.utils.math import Rotation3D
    from flygym_demo.complex_terrain import PreprogrammedSteps, make_locomotion_fly

    fly = make_locomotion_fly(name="showcase_fly", add_adhesion=True, colorize=True)
    world = FlatGroundWorld()
    # Visual marker of the odor source only: no collision, no physics, no sensory role.
    world.mjcf_root.worldbody.add_geom(type=GEOM_TYPES["sphere"], name="showcase_odor_marker",
                                       pos=ODOR_SOURCE["center_xyz_mm"], size=(ODOR_SOURCE["source_radius_mm"], 0.0, 0.0),
                                       rgba=(1.0, 0.72, 0.24, 1.0), contype=0, conaffinity=0)
    world.add_fly(fly, FLY_SPAWN_XYZ_MM, Rotation3D("quat", FLY_SPAWN_QUAT),
                  bodysegs_with_ground_contact=ContactBodiesPreset.TIBIA_TARSUS_ONLY, add_ground_contact_sensors=False)
    sim = Simulation(world)
    preprogrammed = PreprogrammedSteps()
    controller = FastHybridTurningController(timestep=sim.timestep, preprogrammed_steps=preprogrammed)
    reader = FastObservationReader(sim, fly)
    afferents = FlyGymBodyAfferentReader(sim, fly)
    reader.apply(preprogrammed.default_pose, np.ones(6, dtype=bool))
    sim.warmup()
    controller.reset(seed=CONTROLLER_SEED)
    renderer = mujoco.Renderer(sim.mj_model, height=CAMERA_RESOLUTION[0], width=CAMERA_RESOLUTION[1])
    camera = mujoco.MjvCamera()
    mujoco.mjv_defaultCamera(camera)
    camera.type = mujoco.mjtCamera.mjCAMERA_FREE
    camera.distance = 16.0
    camera.azimuth = 135.0
    camera.elevation = -32.0
    steps_per_bin = int(round(BIN_MS / 1000.0 / float(sim.timestep)))
    if not math.isclose(steps_per_bin * float(sim.timestep), BIN_MS / 1000.0, rel_tol=1e-9):
        raise RuntimeError("physics timestep does not divide the 5 ms neural bin")
    return {"fly": fly, "sim": sim, "controller": controller, "reader": reader, "afferents": afferents,
            "renderer": renderer, "camera": camera, "steps_per_bin": steps_per_bin, "mujoco": mujoco}


def run(run_dir: Path, duration_s: float) -> dict[str, Any]:
    from PIL import Image
    from flybrain.body_afferents import BodyAfferentMap
    from flybrain.neural_runtime import FixedReadoutDecoder, OBSERVATION_INTERVAL_MS
    from flybrain.odor_world import (ODORANT_RECEPTORS, OdorSource, ORNTransduction, ReceptorIndex,
                                     antenna_positions_from_simulation, currents_for_rates)

    prepare_record = json.loads((run_dir / "prepare.json").read_text(encoding="utf-8"))
    if file_sha256(run_dir / "indices.npz") != prepare_record["indices_sha256"]:
        raise RuntimeError("indices.npz differs from its prepare record")
    if not math.isclose(OBSERVATION_INTERVAL_MS, OBSERVATION_BINS * BIN_MS):
        raise RuntimeError("observation interval changed in neural_runtime; update OBSERVATION_BINS")
    plan = json.loads(COMPARATOR_PLAN.read_text(encoding="utf-8"))
    model_manifest = json.loads((ROOT / ".runtime/brain/source/outputs/doom/malecns_v1/manifest.json").read_text(encoding="utf-8"))
    bins = int(round(duration_s * 1000.0 / BIN_MS))
    if bins < OBSERVATION_BINS or not math.isclose(bins * BIN_MS, duration_s * 1000.0, abs_tol=1e-6):
        raise ValueError("duration must be a whole number of 5 ms bins and at least one observation")
    with np.load(run_dir / "indices.npz") as archive:
        indices = {k: archive[k] for k in archive.files}
    ids = indices["ids"]
    n = int(len(ids))
    receptors = ReceptorIndex(indices["ann_type"], indices["ann_root_side"], indices["ann_entry_nerve"])
    if ORN_TYPE not in receptors.types or ORN_TYPE not in ODORANT_RECEPTORS[ODORANT]["orn_types"]:
        raise RuntimeError("declared odorant to ORN mapping is not present in this graph")
    orn_groups = {side: receptors.indices(ORN_TYPE, side) for side in ("L", "R", "unknown")}
    orn_all = np.concatenate(list(orn_groups.values()))
    afferent_map = BodyAfferentMap(ids, {"bodyId": ids, "class": indices["ann_class"], "subclass": indices["ann_subclass"],
                                         "entryNerve": indices["ann_entry_nerve"], "somaSide": indices["ann_soma_side"],
                                         "rootSide": indices["ann_root_side"]})
    kc = indices["kc"]
    readout_names = [str(v) for v in indices["readout_names"]]
    readout_indices = indices["readout_indices"]
    source = OdorSource.from_dict(ODOR_SOURCE)
    transduction = ORNTransduction(3)          # left, right, unknown-side (mean) concentrations

    started = time.perf_counter()
    brain, damping = build_brain(indices, plan)
    decoder = FixedReadoutDecoder(model_manifest["readouts"])
    body = build_body()
    sim, controller, reader, afferents = body["sim"], body["controller"], body["reader"], body["afferents"]
    thorax_id = reader.thorax_id
    setup_wall = time.perf_counter() - started

    frames_dir = run_dir / "frames"
    frames_dir.mkdir(exist_ok=False)
    total = np.zeros(bins, dtype=np.int64)
    active = np.zeros(bins, dtype=np.int32)
    kc_counts = np.zeros((bins, len(kc)), dtype=np.int16)
    kc_active = np.zeros(bins, dtype=np.int32)
    readout_counts = np.zeros((bins, len(readout_indices)), dtype=np.int16)
    orn_rate = np.zeros((bins, 3), dtype=np.float32)      # transduction rate L, R, unknown
    orn_spikes = np.zeros(bins, dtype=np.int32)
    odor = np.zeros((bins, 2), dtype=np.float64)          # concentration at left, right funiculus
    antennae = np.zeros((bins, 2, 3), dtype=np.float64)
    position = np.zeros((bins, 3), dtype=np.float64)
    heading = np.zeros(bins, dtype=np.float64)
    drives = np.zeros((bins, 3, 6), dtype=np.float32)     # chordotonal, campaniform, tactile per leg
    afferent_driven = np.zeros(bins, dtype=np.int32)
    body_drive = np.zeros((bins, 2), dtype=np.float64)
    kernel_wall = np.zeros(bins, dtype=np.float64)
    frame_bins: list[int] = []
    drive = np.zeros(2, dtype=np.float64)
    counts_total = np.zeros(n, dtype=np.int64)
    channels = ("chordotonal", "campaniform", "tactile")
    loop_started = time.perf_counter()
    for row in range(bins):
        pose = antenna_positions_from_simulation(sim.mj_model, sim.mj_data, body["fly"].name)
        left = np.asarray(pose["antennae"]["left_xyz_mm"]); right = np.asarray(pose["antennae"]["right_xyz_mm"])
        concentration = source.concentration(np.vstack((left, right)))
        rates = transduction.step(np.asarray([concentration[0], concentration[1], 0.5 * concentration.sum()]), BIN_MS)
        currents = currents_for_rates(rates)
        sample = afferents.read()
        current = afferent_map.current(sample)                 # fresh float32 vector, afferent populations set
        leg_drives = afferent_map.leg_drives(sample)
        for side_index, side in enumerate(("L", "R", "unknown")):
            current[orn_groups[side]] = np.float32(currents[side_index])
        counts, wall = damping.step_with_current(current, BIN_MS)
        counts_total += counts
        total[row] = counts.sum(dtype=np.int64)
        active[row] = np.count_nonzero(counts)
        kc_counts[row] = counts[kc]
        kc_active[row] = np.count_nonzero(counts[kc])
        readout_counts[row] = counts[readout_indices]
        orn_rate[row] = rates
        orn_spikes[row] = counts[orn_all].sum()
        odor[row] = concentration
        antennae[row, 0], antennae[row, 1] = left, right
        position[row] = sim.mj_data.xpos[thorax_id]
        heading[row] = heading_from_xmat(sim.mj_data.xmat[thorax_id])
        for c, name in enumerate(channels):
            drives[row, c] = leg_drives[name]
        afferent_driven[row] = np.count_nonzero(current) - np.count_nonzero(current[orn_all])
        kernel_wall[row] = wall
        if (row + 1) % OBSERVATION_BINS == 0:
            decoded = decoder.decode(counts_total.astype(np.int32), OBSERVATION_INTERVAL_MS / 1000.0)
            drive = np.asarray(decoded["body_drive"], dtype=np.float64)
            counts_total.fill(0)
        body_drive[row] = drive
        for _ in range(body["steps_per_bin"]):
            joint_angles, adhesion = controller.step(drive, *reader.read())
            reader.apply(joint_angles, adhesion)
            sim.step()
        if row % FRAME_EVERY_BINS == 0:
            body["camera"].lookat[:] = sim.mj_data.xpos[thorax_id]
            body["renderer"].update_scene(sim.mj_data, body["camera"])
            Image.fromarray(body["renderer"].render()).save(frames_dir / f"{row:06d}.jpg", format="JPEG", quality=88)
            frame_bins.append(row)
        if row % 200 == 199:
            print(json.dumps({"sim_s": (row + 1) * BIN_MS / 1000.0, "wall_s": round(time.perf_counter() - loop_started, 1),
                              "spikes_bin": int(total[row]), "kc_active": int(kc_active[row]),
                              "orn_hz": [round(float(v), 1) for v in rates[:2]], "drive": [round(float(v), 3) for v in drive],
                              "pos": [round(float(v), 2) for v in position[row][:2]]}), flush=True)
    loop_wall = time.perf_counter() - loop_started
    trace_path = run_dir / "trace.npz"
    np.savez_compressed(trace_path, bin_ms=BIN_MS, total_spikes=total, active_neurons=active, kc_counts=kc_counts,
                        kc_active=kc_active, kc_indices=kc, readout_counts=readout_counts, readout_names=np.asarray(readout_names),
                        orn_rate_hz=orn_rate, orn_spikes=orn_spikes, odor_concentration=odor, antennae_xyz_mm=antennae,
                        position_mm=position, heading_rad=heading, afferent_drives=drives, afferent_channels=np.asarray(channels),
                        afferent_driven_cells=afferent_driven, body_drive=body_drive, kernel_wall_s=kernel_wall,
                        frame_bins=np.asarray(frame_bins, dtype=np.int64))
    seconds = bins * BIN_MS / 1000.0
    per_second = responder_fraction(kc_counts, int(round(1000.0 / BIN_MS)))
    sustained_active = int((counts_total > 0).sum())
    summary = {
        "simulated_s": seconds, "bins": bins, "setup_wall_s": setup_wall, "loop_wall_s": loop_wall,
        "kernel_wall_s": float(kernel_wall.sum()), "wall_per_bin_ms": 1000.0 * loop_wall / bins,
        "graph_spikes_total": int(total.sum()), "graph_spikes_per_bin_mean": float(total.mean()), "graph_spikes_per_bin_max": int(total.max()),
        "active_neurons_per_bin_mean": float(active.mean()), "active_neurons_per_bin_max": int(active.max()),
        "kc_cells": int(len(kc)), "kc_active_per_bin_mean": float(kc_active.mean()), "kc_active_per_bin_max": int(kc_active.max()),
        "kc_responder_fraction_per_second": [float(v) for v in per_second],
        "kc_responder_fraction_whole_clip": float((kc_counts.sum(axis=0) > 0).mean()),
        "kc_responder_fraction_first_200ms": float((kc_counts[:40].sum(axis=0) > 0).mean()),
        "kc_responder_fraction_after_1s": float((kc_counts[200:].sum(axis=0) > 0).mean()) if bins > 200 else None,
        "readout_spikes": {name: int(readout_counts[:, i].sum()) for i, name in enumerate(readout_names)},
        "orn_cells_driven": {side: int(len(v)) for side, v in orn_groups.items()},
        "orn_rate_hz": {"left_max": float(orn_rate[:, 0].max()), "right_max": float(orn_rate[:, 1].max()),
                        "left_final": float(orn_rate[-1, 0]), "right_final": float(orn_rate[-1, 1])},
        "orn_da1_spikes_total": int(orn_spikes.sum()),
        "odor_concentration": {"left_min": float(odor[:, 0].min()), "left_max": float(odor[:, 0].max()),
                               "right_min": float(odor[:, 1].min()), "right_max": float(odor[:, 1].max())},
        "afferent_driven_cells": {"min": int(afferent_driven.min()), "max": int(afferent_driven.max()), "mean": float(afferent_driven.mean())},
        "afferent_drive_mean_by_channel": {name: float(drives[:, i].mean()) for i, name in enumerate(channels)},
        "body_drive": {"left_mean": float(body_drive[:, 0].mean()), "right_mean": float(body_drive[:, 1].mean()),
                       "left_max": float(body_drive[:, 0].max()), "right_max": float(body_drive[:, 1].max())},
        "fly_start_xy_mm": [float(v) for v in position[0][:2]], "fly_end_xy_mm": [float(v) for v in position[-1][:2]],
        "fly_displacement_mm": float(np.linalg.norm(position[-1][:2] - position[0][:2])),
        "fly_path_length_mm": float(np.linalg.norm(np.diff(position[:, :2], axis=0), axis=1).sum()),
        "heading_start_rad": float(heading[0]), "heading_end_rad": float(heading[-1]),
        "distance_to_source_start_mm": float(np.linalg.norm(position[0] - np.asarray(ODOR_SOURCE["center_xyz_mm"]))),
        "distance_to_source_end_mm": float(np.linalg.norm(position[-1] - np.asarray(ODOR_SOURCE["center_xyz_mm"]))),
        "frames": len(frame_bins), "sustained_active_last_observation": sustained_active,
    }
    sources = ["scripts/record_showcase.py", "scripts/probe_olfactory_route.py", "flybrain/odor_world.py", "flybrain/body_afferents.py",
               "flybrain/damped.py", "flybrain/native/kernel_damped.cpp", "flybrain/controller.py", "flybrain/neural_runtime.py",
               str(COMPARATOR_PLAN.relative_to(ROOT)).replace("\\", "/")]
    record = {
        "schema": SCHEMA, "status": "complete", "recorded_utc": datetime.now(UTC).isoformat(),
        "what_ran_where": {
            "prepare": prepare_record["process"],
            "run": "ONE process in the flygym venv: full 166,700-neuron damped NativeBrain (pinned DOOMFLY kernel + FlyBrain damped kernel via ctypes), "
                   "FlyGym/MuJoCo body, FastHybridTurningController, FixedReadoutDecoder, odor world and body-afferent reader",
            "run_python": sys.executable, "http_bridge_used": False, "scripted_fly_path": False},
        "label": FOOTER,
        "brain": {"neurons": n, "edges": int(brain.ptr[-1]), "comparator_plan": str(COMPARATOR_PLAN.relative_to(ROOT)).replace("\\", "/"),
                  "edge_rule": plan["edge_rule"], "eln_to_eln_weight": plan["eln_to_eln_weight"], "gap_coupling": plan["gap_coupling"],
                  "slow_inhibition": plan.get("slow_inhibition"), "slow_inhibition_edges": int(len(indices["slow_edges"])),
                  "damping": damping.parameters(), "zeroed_eln_to_pn_edges": int(len(indices["zero_edges"])),
                  "eln_to_eln_edges": int(len(indices["eln_eln_edges"])), "lamina_tonic_bias": 0.0,
                  "input": "external current only: odor door on ORN_DA1 (L/R/unknown-side cells) plus body afferents; no retinal or lamina drive"},
        "odor_world": {"source": source.to_record(), "plume": "steady still-air point-source diffusion, present from t=0",
                       "transduction": transduction.state(), "orn_type": ORN_TYPE, "receptor_mapping": ODORANT_RECEPTORS[ODORANT],
                       "sampling": "left and right funiculus bodies of the FlyGym fly; unknown-side cells at the mean concentration",
                       "palp_orn_excluded": receptors.palp_excluded_count},
        "body_afferents": afferent_map.summary(),
        "adapter": {"decoder": "flybrain.neural_runtime.FixedReadoutDecoder (DNp20/DNpe017 fixed BCI equations, declared CPG amplitude adapter)",
                    "observation_interval_ms": OBSERVATION_INTERVAL_MS, "controller": "flybrain.controller.FastHybridTurningController",
                    "controller_seed": CONTROLLER_SEED, "readouts": model_manifest["readouts"]},
        "timing": {"bin_ms": BIN_MS, "physics_steps_per_bin": body["steps_per_bin"], "physics_timestep_s": float(sim.timestep),
                   "frame_every_bins": FRAME_EVERY_BINS, "camera_resolution": list(CAMERA_RESOLUTION)},
        "world": {"arena": "flat_ground", "fly_spawn_xyz_mm": FLY_SPAWN_XYZ_MM, "fly_spawn_quat": FLY_SPAWN_QUAT,
                  "odor_marker": "non-colliding sphere at the source, visual only"},
        "summary": summary,
        "files": {"trace": "trace.npz", "trace_sha256": file_sha256(trace_path), "frames_dir": "frames", "indices_sha256": prepare_record["indices_sha256"]},
        "source_sha256": {p: file_sha256(ROOT / p) for p in sources},
        "data_sha256": {"graph": file_sha256(GRAPH), "pinned_kernel": file_sha256(PINNED_DLL),
                        "damped_kernel": file_sha256(ROOT / ".runtime/brain/flybrain-native/libneural_damped.dll"),
                        **prepare_record["data_sha256"]},
        "not_shown": ["no learning rule or plasticity", "no steering, target or reward", "no retinal or lamina input",
                      "no wind, no plume time dependence", "palp ORNs not sampled", "wing and haltere afferents unmapped"],
    }
    if record["data_sha256"]["graph"] != prepare_record["data_sha256"]["graph"]:
        record["status"] = "technical_failure"
    write_json(run_dir / "run.json", record)
    print(json.dumps({"stage": "run", "status": record["status"], "loop_wall_s": round(loop_wall, 1),
                      "spikes": summary["graph_spikes_total"], "kc_frac_clip": round(summary["kc_responder_fraction_whole_clip"], 4)}), flush=True)
    return record


# ---------------------------------------------------------------------------
# render: frames plus three live traces (flygym venv)
# ---------------------------------------------------------------------------

def render(run_dir: Path, fps: float = 25.0) -> Path:
    from PIL import Image, ImageDraw, ImageFont
    import imageio

    record = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if record.get("schema") != SCHEMA or record.get("status") != "complete":
        raise ValueError("run.json is not a complete showcase record")
    if file_sha256(run_dir / "trace.npz") != record["files"]["trace_sha256"]:
        raise ValueError("trace.npz differs from run.json")
    with np.load(run_dir / "trace.npz") as archive:
        trace = {k: archive[k] for k in archive.files}
    bins = int(len(trace["total_spikes"]))
    frame_bins = [int(v) for v in trace["frame_bins"]]
    if not frame_bins:
        raise ValueError("no frames recorded")
    odor = trace["odor_concentration"]; kc = trace["kc_active"]; spikes = trace["total_spikes"]
    orn = trace["orn_rate_hz"]; pos = trace["position_mm"]; hdg = trace["heading_rad"]; drive = trace["body_drive"]
    width, height = 1280, 720
    left_w = 640
    ink, paper, muted, line = (24, 60, 51), (252, 250, 242), (94, 114, 104), (196, 207, 189)
    colors = {"odor": ((65, 108, 128), (180, 122, 60)), "kc": ((53, 96, 78),), "spikes": ((24, 60, 51),)}

    def font(size: int, bold: bool = False):
        candidate = Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf")
        return ImageFont.truetype(str(candidate), size=size) if candidate.exists() else ImageFont.load_default()

    f_title, f_small, f_foot = font(16, True), font(13), font(12)
    panels = [
        ("Odor at antennae (cVA, plume units; blue left, amber right)", "odor", [odor[:, 0], odor[:, 1]], float(odor.max())),
        (f"Kenyon cells active per 5 ms bin (of {len(trace['kc_indices']):,})", "kc", [kc.astype(float)], float(max(kc.max(), 1))),
        ("Whole-graph spikes per 5 ms bin (166,700 neurons)", "spikes", [spikes.astype(float)], float(max(spikes.max(), 1))),
    ]
    panel_h = 178
    x0, x1 = left_w + 30, width - 24
    seconds = bins * BIN_MS / 1000.0
    output = run_dir / "showcase.mp4"
    try:
        writer = imageio.get_writer(str(output), fps=fps, codec="libx264", quality=8, macro_block_size=None, format="FFMPEG")
    except Exception as error:  # ffmpeg unavailable: GIF fallback
        print(json.dumps({"stage": "render", "mp4_unavailable": repr(error), "fallback": "gif"}), flush=True)
        output = run_dir / "showcase.gif"
        writer = imageio.get_writer(str(output), duration=1000.0 / fps, loop=0)
    with writer:
        for row in frame_bins:
            canvas = Image.new("RGB", (width, height), (242, 238, 223))
            draw = ImageDraw.Draw(canvas)
            frame = Image.open(run_dir / "frames" / f"{row:06d}.jpg").convert("RGB")
            canvas.paste(frame, (0, 40))
            draw.text((12, 12), "Arena camera: FlyGym/MuJoCo body, existing gait controller; amber sphere marks the cVA source", font=f_small, fill=ink)
            t = row * BIN_MS / 1000.0
            info = (f"t = {t:5.2f} s   position ({pos[row, 0]:+.1f}, {pos[row, 1]:+.1f}) mm   heading {math.degrees(hdg[row]):+.0f} deg   "
                    f"ORN_DA1 rate L {orn[row, 0]:.0f} R {orn[row, 1]:.0f} Hz")
            draw.text((12, 530), info, font=f_small, fill=ink)
            draw.text((12, 552), f"Adapter drive L {drive[row, 0]:.2f} R {drive[row, 1]:.2f}: existing DNp20/DNpe017 readout adapter output; no steering rule added.",
                      font=f_small, fill=muted)
            for k, (title, key, series_list, y_max) in enumerate(panels):
                top = 40 + k * (panel_h + 22)
                box = (x0, top + 30, x1, top + panel_h - 14)
                draw.rounded_rectangle((x0 - 8, top, x1 + 8, top + panel_h), radius=10, fill=paper, outline=line, width=2)
                draw.text((x0, top + 6), title, font=f_title, fill=ink)
                draw.line([(box[0], box[3]), (box[2], box[3])], fill=line, width=1)
                draw.text((box[2] - 30, box[3] + 1), f"{seconds:.0f} s", font=f_foot, fill=muted)
                draw.text((box[0], box[3] + 1), "0 s", font=f_foot, fill=muted)
                draw.text((box[2] - 80, box[1] - 14), f"max {y_max:.3g}", font=f_foot, fill=muted)
                for series, color in zip(series_list, colors[key]):
                    points = trace_points(series, row + 1, box, bins, y_max)
                    if len(points) > 1:
                        draw.line(points, fill=color, width=2)
                    elif points:
                        draw.point(points[0], fill=color)
            draw.text((12, height - 44), FOOTER, font=f_foot, fill=ink)
            draw.text((12, height - 26), "Retained 166,700-neuron MaleCNS LIF proxy with measured antennal-lobe damping and slow inhibition, measured ORN transduction, "
                      "declared body afferents. Run: " + run_dir.name, font=f_foot, fill=muted)
            writer.append_data(np.asarray(canvas))
    record["files"]["clip"] = output.name
    record["files"]["clip_sha256"] = file_sha256(output)
    record["files"]["clip_fps"] = fps
    write_json(run_dir / "run.json", record)
    print(json.dumps({"stage": "render", "clip": str(output), "frames": len(frame_bins)}), flush=True)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("prepare", "run", "render"))
    parser.add_argument("--run-dir", type=Path, default=None, help="showcase directory (created by prepare)")
    parser.add_argument("--duration-s", type=float, default=30.0)
    parser.add_argument("--fps", type=float, default=25.0)
    args = parser.parse_args()
    if args.stage == "prepare":
        run_dir = args.run_dir or OUTPUT_ROOT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        prepare(run_dir)
        return 0
    if args.run_dir is None:
        raise SystemExit("--run-dir is required for run and render")
    if args.stage == "run":
        return 0 if run(args.run_dir, args.duration_s)["status"] == "complete" else 1
    render(args.run_dir, args.fps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
