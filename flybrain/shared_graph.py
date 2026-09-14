"""Shared, memory-mapped copy of the pinned DOOMFLY graph.

The pinned graph ships as a compressed .npz (250 MB on disk, 250 MB decoded per
process). Every NativeBrain instance decoded it again, so each worker process of
the parallel probes carried private copies of arrays that never change. This
module stores the graph once as uncompressed .npy files under
.runtime/brain/derived/graph-<sha256 prefix>/ and memory-maps the read-only
arrays (ptr, post, ids, superclass, base weight), so the operating system's page
cache holds one copy for every process. Only the mutable synaptic weight vector
is private per brain.

``make_brain`` builds a real NativeBrain instance from the shared arrays without
touching the pinned wrapper: it applies the same validation as
doom.engine.Brain.__init__ and the same initial state as
doom.native.NativeBrain.__init__, in the same order, so the simulation is bit
for bit the one the path constructor gives (tests/test_memory_diet_parity.py).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

import numpy as np

from flybrain.brain_probe import file_sha256

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / ".runtime/brain/derived"
MAPPED = ("ptr", "post", "weight", "ids", "superclass")  # memory-mapped, read-only
SMALL = ("retina", "uv", "confidence", "hexes", "lamina", "sugar")  # loaded privately (kilobytes)
SCHEMA = "flybrain.shared_graph.v1"


class SharedGraph:
    """Read-only graph arrays shared through the page cache plus the source's small arrays."""

    def __init__(self, directory: Path, manifest: dict[str, Any]) -> None:
        self.directory = Path(directory)
        self.manifest = manifest
        self.graph_sha256 = str(manifest["graph_sha256"])
        self.graph_path = Path(manifest["graph_path"])
        self.arrays: dict[str, np.ndarray] = {}
        for name in MAPPED:
            self.arrays[name] = np.load(self.directory / f"{name}.npy", mmap_mode="r")
        with np.load(self.directory / "small.npz", allow_pickle=False) as small:
            for name in SMALL:
                self.arrays[name] = np.ascontiguousarray(small[name])
        self.n = int(len(self.arrays["ids"]))
        self.edge_count = int(len(self.arrays["post"]))

    def __getattr__(self, name: str) -> np.ndarray:
        arrays = self.__dict__.get("arrays")
        if arrays is not None and name in arrays:
            return arrays[name]
        raise AttributeError(name)


def derived_dir(graph_path: Path, graph_sha256: str | None = None) -> tuple[Path, str]:
    sha = graph_sha256 or file_sha256(Path(graph_path))
    return DERIVED / f"graph-{sha[:16]}", sha


def _build(graph_path: Path, directory: Path, sha: str) -> None:
    DERIVED.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=directory.name + ".", dir=DERIVED))
    try:
        with np.load(graph_path, allow_pickle=False) as source:
            keys = sorted(source.files)
            for name in MAPPED:
                value = np.ascontiguousarray(source[name])
                np.save(staging / f"{name}.npy", value)
                del value
            np.savez(staging / "small.npz", **{name: source[name] for name in SMALL})
        # Verify the uncompressed copies against the source before publishing them.
        with np.load(graph_path, allow_pickle=False) as source:
            for name in MAPPED:
                copy = np.load(staging / f"{name}.npy", mmap_mode="r")
                original = source[name]
                if copy.dtype != original.dtype or copy.shape != original.shape or not np.array_equal(copy, original):
                    raise RuntimeError(f"derived graph array {name} does not match the source npz")
                del copy, original
        manifest = {"schema": SCHEMA, "graph_path": str(Path(graph_path).resolve()), "graph_sha256": sha, "keys": keys,
                    "mapped": list(MAPPED), "small": list(SMALL),
                    "files": {f"{name}.npy": file_sha256(staging / f"{name}.npy") for name in MAPPED}}
        (staging / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        try:
            os.rename(staging, directory)
        except OSError:
            if not (directory / "manifest.json").is_file():  # nobody else published it either
                raise
            shutil.rmtree(staging, ignore_errors=True)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def load_shared_graph(graph_path: Path, graph_sha256: str | None = None) -> SharedGraph:
    """Memory-map the derived copy of ``graph_path``, building it on first use."""
    graph_path = Path(graph_path)
    directory, sha = derived_dir(graph_path, graph_sha256)
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        _build(graph_path, directory, sha)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != SCHEMA or manifest.get("graph_sha256") != sha:
        raise RuntimeError(f"derived graph directory {directory} does not describe {graph_path}")
    return SharedGraph(directory, manifest)


def make_brain(native_brain_class: type, shared: SharedGraph, dt: float = 0.1) -> Any:
    """A NativeBrain whose read-only arrays are the shared memory maps.

    Mirrors doom.engine.Brain.__init__ (validation, initial state) and
    doom.native.NativeBrain.__init__ (previous_drive, last) without reading the
    npz. The weight vector is a private copy of the base weights.
    """
    if dt != 0.1:
        raise ValueError("This audited kernel supports only dt=0.1 ms.")
    brain = native_brain_class.__new__(native_brain_class)
    for name in ("ptr", "post", "ids", "retina", "uv", "lamina", "sugar", "superclass"):
        setattr(brain, name, shared.arrays[name])
    brain.weight = np.array(shared.arrays["weight"], dtype=np.float32, order="C")  # private, mutable
    n = len(brain.ids)
    for name, dtype in [("ptr", np.int64), ("post", np.int32), ("weight", np.float32), ("ids", np.int64),
                        ("retina", np.int32), ("lamina", np.int32), ("sugar", np.int32)]:
        x = getattr(brain, name)
        if x.ndim != 1 or x.dtype != dtype or not x.flags.c_contiguous:
            raise ValueError(f"Invalid native graph array: {name}")
    if (n < 1 or brain.ptr.shape != (n + 1,) or brain.ptr[0] != 0 or brain.ptr[-1] != len(brain.post)
            or np.any(np.diff(brain.ptr) < 0) or len(brain.weight) != len(brain.post)):
        raise ValueError("Invalid CSR graph")
    if not np.isfinite(brain.weight).all():
        raise ValueError("Nonfinite synaptic weight")
    for x in [brain.post, brain.retina, brain.lamina, brain.sugar]:
        if np.any(x < 0) or np.any(x >= n):
            raise ValueError("Graph index out of bounds")
    if (brain.uv.shape != (len(brain.retina), 2) or not np.isfinite(brain.uv).all() or np.any(brain.uv < 0)
            or np.any(brain.uv > 1)):
        raise ValueError("Invalid receptor UV coordinates")
    brain.dt = dt
    brain.n = len(brain.ids)
    brain.cursor = 0
    brain.v = np.full(brain.n, -52, dtype=np.float32)
    brain.g = np.zeros(brain.n, dtype=np.float32)
    brain.drive = np.zeros(brain.n, dtype=np.float32)
    brain.refractory = np.zeros(brain.n, dtype=np.int16)
    brain.queue = np.zeros((int(round(1.8 / dt)) + 1, brain.n), dtype=np.int32)
    brain.queue_count = np.zeros(brain.queue.shape[0], dtype=np.int32)
    brain.counts = np.zeros(brain.n, dtype=np.int32)
    brain.luminance = np.zeros(len(brain.retina), dtype=np.float32)
    brain.active = np.zeros(brain.n, dtype=np.int32)
    brain.active_flag = np.zeros(brain.n, dtype=np.uint8)
    initial = np.unique(np.r_[brain.retina, brain.lamina, brain.sugar])
    brain.active[:len(initial)] = initial
    brain.active_flag[initial] = 1
    brain.nactive = np.asarray([len(initial)], dtype=np.int32)
    brain.total_spikes = 0
    brain.sim_ms = 0
    # doom.native.NativeBrain.__init__
    brain.previous_drive = np.zeros(brain.n, dtype=np.float32)
    brain.last = np.full(brain.n, -1, dtype=np.int64)
    brain.shared_graph_sha256 = shared.graph_sha256  # lets configure_brain key its cache without rehashing the npz
    return brain


def lower_process_priority() -> str:
    """Run this process below normal priority so a full-machine sweep leaves the desktop responsive."""
    try:
        import psutil
        proc = psutil.Process()
        if os.name == "nt":
            proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
            return "below_normal"
        proc.nice(10)
        return "nice_10"
    except Exception as error:  # priority is a courtesy, never a failure
        return f"unchanged ({error!r})"


def default_workers(per_worker_bytes: int, reserve_threads: int = 2) -> int:
    """cpu_count minus reserved threads, capped by available memory over the measured footprint."""
    cpus = max(1, (os.cpu_count() or 1) - reserve_threads)
    try:
        import psutil
        available = int(psutil.virtual_memory().available)
        by_memory = max(1, int(available * 0.8) // max(1, int(per_worker_bytes)))
    except Exception:
        by_memory = cpus
    return max(1, min(cpus, by_memory))
