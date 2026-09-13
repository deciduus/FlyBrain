"""Validated static MaleCNS soma geometry and exact spike summaries.

The exported points are source ``somaLocation`` values. Missing somata remain
unplaced, and this module does not infer morphology or anatomical registration.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime
import hashlib
import json
import math
import os
from pathlib import Path
import threading
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRAPH_PATH = PROJECT_ROOT / ".runtime" / "brain" / "source" / "outputs" / "doom" / "malecns_v1" / "graph.npz"
DEFAULT_ANNOTATIONS_PATH = PROJECT_ROOT / ".runtime" / "brain" / "data" / "annotations.feather"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / ".runtime" / "brain" / "anatomy"
SCHEMA_VERSION = 1
STATIC_SCHEMA = "flybrain.anatomy.static.v1"
ACTIVITY_SCHEMA = "flybrain.anatomy.activity.v1"
OBSERVATION_INTERVAL_MS = 20.0


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _write_array(path: Path, values: np.ndarray) -> dict[str, Any]:
    temporary = path.with_name(path.name + ".tmp")
    contiguous = np.ascontiguousarray(values)
    with temporary.open("wb") as handle:
        contiguous.tofile(handle)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)
    return {
        "path": path.name,
        "dtype": contiguous.dtype.str,
        "shape": list(contiguous.shape),
        "bytes": path.stat().st_size,
        "sha256": _sha256(path),
    }


def export_anatomy(
    graph_path: Path = DEFAULT_GRAPH_PATH,
    annotations_path: Path = DEFAULT_ANNOTATIONS_PATH,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> Path:
    """Join official annotations to the graph IDs and export compact arrays."""
    import pyarrow.feather as feather

    graph_path = Path(graph_path).resolve()
    annotations_path = Path(annotations_path).resolve()
    output_dir = Path(output_dir).resolve()
    if not graph_path.is_file() or not annotations_path.is_file():
        raise FileNotFoundError("MaleCNS graph and annotations must exist before anatomy export")
    output_dir.mkdir(parents=True, exist_ok=True)

    with np.load(graph_path, allow_pickle=False) as graph:
        graph_ids_raw = np.asarray(graph["ids"])
    if graph_ids_raw.ndim != 1 or graph_ids_raw.size == 0:
        raise RuntimeError("graph ids must be a nonempty one-dimensional array")
    if not np.issubdtype(graph_ids_raw.dtype, np.integer):
        raise RuntimeError("graph ids must be integers")
    if np.any(graph_ids_raw <= 0) or np.unique(graph_ids_raw).size != graph_ids_raw.size:
        raise RuntimeError("graph ids must be unique positive integers")
    graph_ids = graph_ids_raw.astype("<u8", copy=False)

    annotations = feather.read_table(
        annotations_path, columns=["bodyId", "somaLocation", "superclass"]
    ).to_pandas()
    if annotations["bodyId"].duplicated().any():
        raise RuntimeError("annotation bodyId values must be unique")
    annotations = annotations.set_index("bodyId").reindex(graph_ids_raw.astype(np.int64, copy=False))
    if annotations.index.hasnans or annotations["superclass"].isna().any():
        raise RuntimeError("every graph id must have a source superclass annotation")

    labels = sorted(str(value) for value in annotations["superclass"].unique())
    if len(labels) > 256:
        raise RuntimeError("superclass labels exceed uint8 capacity")
    label_to_index = {label: index for index, label in enumerate(labels)}
    superclass_indices = np.fromiter(
        (label_to_index[str(value)] for value in annotations["superclass"]),
        dtype=np.uint8,
        count=graph_ids.size,
    )

    placed_mask = annotations["somaLocation"].notna().to_numpy(dtype=bool)
    placed_graph_indices = np.flatnonzero(placed_mask).astype("<u4")
    raw_positions: list[np.ndarray] = []
    for graph_index, value in enumerate(annotations["somaLocation"]):
        if not placed_mask[graph_index]:
            continue
        position = np.asarray(value)
        if position.shape != (3,) or not np.issubdtype(position.dtype, np.integer):
            raise RuntimeError(f"somaLocation for graph index {graph_index} is not an integer XYZ triplet")
        if not np.all(np.isfinite(position)):
            raise RuntimeError(f"somaLocation for graph index {graph_index} is non-finite")
        raw_positions.append(position.astype(np.int64, copy=False))
    positions_int64 = np.vstack(raw_positions) if raw_positions else np.empty((0, 3), dtype=np.int64)
    positions = positions_int64.astype("<f4")
    if not np.array_equal(positions.astype(np.int64), positions_int64):
        raise RuntimeError("float32 positions do not exactly preserve source integer coordinates")

    neuron_count = int(graph_ids.size)
    placed_count = int(placed_graph_indices.size)
    total_by_category = np.bincount(superclass_indices, minlength=len(labels)).astype(np.int64)
    placed_by_category = np.bincount(
        superclass_indices[placed_graph_indices], minlength=len(labels)
    ).astype(np.int64)
    categories = [
        {
            "index": index,
            "label": label,
            "neuron_count": int(total_by_category[index]),
            "placed_count": int(placed_by_category[index]),
            "unplaced_count": int(total_by_category[index] - placed_by_category[index]),
        }
        for index, label in enumerate(labels)
    ]

    assets = {
        "positions": _write_array(output_dir / "positions.f32", positions),
        "placed_graph_indices": _write_array(
            output_dir / "placed_graph_indices.u32", placed_graph_indices
        ),
        "body_ids": _write_array(output_dir / "body_ids.u64", graph_ids),
        "superclass_indices": _write_array(
            output_dir / "superclass_indices.u8", superclass_indices
        ),
    }
    manifest = {
        "schema": STATIC_SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "available": True,
        "exported_utc": _utc_now(),
        "coordinate_frame": {
            "name": "MaleCNS_EM_raw",
            "units": "raw_voxels",
            "axis_order": ["x", "y", "z"],
            "registration_confirmed": False,
            "note": "Unmodified somaLocation values from the source annotations; no inferred UV, skeleton centroid, or body placement.",
            "raw_bounds": {
                "minimum": positions_int64.min(axis=0).tolist() if placed_count else None,
                "maximum": positions_int64.max(axis=0).tolist() if placed_count else None,
            },
        },
        "neuron_count": neuron_count,
        "placed_count": placed_count,
        "unplaced_count": neuron_count - placed_count,
        "categories": categories,
        "assets": assets,
        "source": {
            "release": "MaleCNS v1.0",
            "coverage": "brain_and_ventral_nerve_cord",
            "license": "CC BY 4.0",
            "source_page": "https://male-cns.janelia.org/download/",
            "graph_sha256": _sha256(graph_path),
            "annotations_sha256": _sha256(annotations_path),
        },
        "validation": {
            "graph_ids_unique": True,
            "annotation_join_exact": True,
            "positions_finite_integer_triplets": True,
            "positions_float32_exact": True,
            "category_count": len(labels),
            "category_neuron_conservation": int(total_by_category.sum()) == neuron_count,
            "placed_unplaced_conservation": placed_count + neuron_count - placed_count == neuron_count,
        },
    }
    if not all(
        value is True
        for key, value in manifest["validation"].items()
        if key.endswith("conservation") or key.endswith("exact") or key.endswith("unique") or key.endswith("triplets")
    ):
        raise RuntimeError("anatomy export validation failed")
    manifest_path = output_dir / "manifest.json"
    temporary_manifest = output_dir / "manifest.json.tmp"
    temporary_manifest.write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    temporary_manifest.replace(manifest_path)
    return manifest_path


class AnatomyObserver:
    """Hold one validated mapping and publish only the latest spike summary."""

    def __init__(self, export_dir: Path = DEFAULT_OUTPUT_DIR, *, verify_hashes: bool = True) -> None:
        export_dir = Path(export_dir).resolve()
        manifest_path = export_dir / "manifest.json"
        if not manifest_path.is_file():
            raise FileNotFoundError("anatomy manifest is missing; run scripts/export_anatomy.py")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema") != STATIC_SCHEMA or manifest.get("schema_version") != SCHEMA_VERSION:
            raise RuntimeError("unsupported anatomy manifest schema")
        if manifest.get("available") is not True:
            raise RuntimeError("anatomy manifest is unavailable")
        self._manifest = manifest
        self._export_dir = export_dir
        self._lock = threading.RLock()
        self._latest: dict[str, Any] | None = None

        self._positions = self._load_asset("positions", verify_hashes)
        self._placed_graph_indices = self._load_asset("placed_graph_indices", verify_hashes)
        self._body_ids = self._load_asset("body_ids", verify_hashes)
        self._superclass_indices = self._load_asset("superclass_indices", verify_hashes)
        self._neuron_count = int(manifest["neuron_count"])
        self._labels = [str(item["label"]) for item in manifest["categories"]]
        if self._body_ids.shape != (self._neuron_count,):
            raise RuntimeError("body_ids shape does not match neuron_count")
        if self._superclass_indices.shape != (self._neuron_count,):
            raise RuntimeError("superclass_indices shape does not match neuron_count")
        if self._positions.shape != (int(manifest["placed_count"]), 3):
            raise RuntimeError("positions shape does not match placed_count")
        if self._placed_graph_indices.shape != (int(manifest["placed_count"]),):
            raise RuntimeError("placed_graph_indices shape does not match placed_count")
        if np.unique(self._placed_graph_indices).size != self._placed_graph_indices.size:
            raise RuntimeError("placed graph indices are not unique")
        if self._placed_graph_indices.size and int(self._placed_graph_indices.max()) >= self._neuron_count:
            raise RuntimeError("placed graph index is out of range")
        if self._superclass_indices.size and int(self._superclass_indices.max()) >= len(self._labels):
            raise RuntimeError("superclass index is out of range")
        self._placed_mask = np.zeros(self._neuron_count, dtype=bool)
        self._placed_mask[self._placed_graph_indices] = True
        for values in (
            self._positions,
            self._placed_graph_indices,
            self._body_ids,
            self._superclass_indices,
            self._placed_mask,
        ):
            values.flags.writeable = False

    @property
    def manifest(self) -> dict[str, Any]:
        return copy.deepcopy(self._manifest)

    def _load_asset(self, name: str, verify_hash: bool) -> np.ndarray:
        description = self._manifest["assets"][name]
        path = (self._export_dir / description["path"]).resolve()
        if path.parent != self._export_dir or not path.is_file():
            raise RuntimeError(f"anatomy asset {name!r} is missing or outside its export directory")
        if path.stat().st_size != int(description["bytes"]):
            raise RuntimeError(f"anatomy asset {name!r} size mismatch")
        if verify_hash and _sha256(path) != description["sha256"]:
            raise RuntimeError(f"anatomy asset {name!r} hash mismatch")
        dtype = np.dtype(description["dtype"])
        shape = tuple(int(value) for value in description["shape"])
        expected_items = math.prod(shape)
        values = np.fromfile(path, dtype=dtype)
        if values.size != expected_items:
            raise RuntimeError(f"anatomy asset {name!r} element count mismatch")
        return values.reshape(shape)

    def summarize(
        self,
        counts: Any,
        sample_id: int,
        trial_id: int,
        sim_time_s: float,
    ) -> dict[str, Any]:
        for value, name in ((sample_id, "sample_id"), (trial_id, "trial_id")):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or int(value) < 0:
                raise ValueError(f"{name} must be a nonnegative integer")
        sim_time_s = float(sim_time_s)
        if not math.isfinite(sim_time_s) or sim_time_s < 0:
            raise ValueError("sim_time_s must be finite and nonnegative")
        values = np.asarray(counts)
        if values.shape != (self._neuron_count,) or values.dtype == np.bool_:
            raise ValueError(f"counts must have shape ({self._neuron_count},) and integer dtype")
        if not np.issubdtype(values.dtype, np.integer):
            raise ValueError("counts must have an integer dtype")
        if np.issubdtype(values.dtype, np.signedinteger) and np.any(values < 0):
            raise ValueError("counts must be nonnegative")
        if values.size and int(values.max()) > np.iinfo(np.uint32).max:
            raise ValueError("counts exceed uint32 capacity")
        counts64 = values.astype(np.int64, copy=False)
        active_indices = np.flatnonzero(counts64)
        active_counts = counts64[active_indices]
        category_count = len(self._labels)
        category_spikes = np.zeros(category_count, dtype=np.int64)
        np.add.at(category_spikes, self._superclass_indices, counts64)
        category_active = np.bincount(
            self._superclass_indices[active_indices], minlength=category_count
        ).astype(np.int64)
        unplaced_active_indices = active_indices[~self._placed_mask[active_indices]]
        unplaced_category_spikes = np.zeros(category_count, dtype=np.int64)
        np.add.at(
            unplaced_category_spikes,
            self._superclass_indices[~self._placed_mask],
            counts64[~self._placed_mask],
        )
        unplaced_category_active = np.bincount(
            self._superclass_indices[unplaced_active_indices], minlength=category_count
        ).astype(np.int64)
        total_spikes = int(counts64.sum(dtype=np.int64))
        total_active = int(active_indices.size)
        unplaced_spikes = int(unplaced_category_spikes.sum(dtype=np.int64))
        unplaced_active = int(unplaced_active_indices.size)
        categories = [
            {
                "index": index,
                "label": label,
                "spikes": int(category_spikes[index]),
                "active_neurons": int(category_active[index]),
                "placed_spikes": int(category_spikes[index] - unplaced_category_spikes[index]),
                "placed_active_neurons": int(category_active[index] - unplaced_category_active[index]),
                "unplaced_spikes": int(unplaced_category_spikes[index]),
                "unplaced_active_neurons": int(unplaced_category_active[index]),
            }
            for index, label in enumerate(self._labels)
        ]
        summary = {
            "schema": ACTIVITY_SCHEMA,
            "schema_version": SCHEMA_VERSION,
            "available": True,
            "sample_id": int(sample_id),
            "trial_id": int(trial_id),
            "sim_time_s": sim_time_s,
            "source_observation_interval_ms": OBSERVATION_INTERVAL_MS,
            "active": {
                "graph_indices": active_indices.astype(np.uint32).tolist(),
                "spike_counts": active_counts.astype(np.uint32).tolist(),
            },
            "totals": {
                "spikes": total_spikes,
                "active_neurons": total_active,
                "placed_spikes": total_spikes - unplaced_spikes,
                "placed_active_neurons": total_active - unplaced_active,
                "unplaced_spikes": unplaced_spikes,
                "unplaced_active_neurons": unplaced_active,
            },
            "categories": categories,
            "conservation": {
                "spikes": int(category_spikes.sum(dtype=np.int64)) == total_spikes,
                "active_neurons": int(category_active.sum(dtype=np.int64)) == total_active,
                "placed_unplaced_spikes": total_spikes - unplaced_spikes + unplaced_spikes == total_spikes,
                "placed_unplaced_active_neurons": total_active - unplaced_active + unplaced_active == total_active,
            },
        }
        if not all(summary["conservation"].values()):
            raise RuntimeError("anatomy activity conservation failed")
        with self._lock:
            self._latest = summary
        return copy.deepcopy(summary)

    def latest(self) -> dict[str, Any] | None:
        with self._lock:
            return copy.deepcopy(self._latest)
