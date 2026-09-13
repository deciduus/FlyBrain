"""Inspect a fixed MaleCNS MBON11/PPL101 conditioning candidate circuit.

This is an anatomical eligibility audit only.  It never constructs the neural
engine, changes graph weights, delivers cues, or observes experimental
outcomes.  Candidate KCg cells are selected from exact positive CSR afferents
onto ipsilateral MBON11 cells, then partitioned deterministically for later
cue use.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import uuid

import numpy as np
import pyarrow.feather as feather


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / ".runtime" / "brain"
GRAPH = SOURCE_ROOT / "source" / "outputs" / "doom" / "malecns_v1" / "graph.npz"
ANNOTATIONS = SOURCE_ROOT / "data" / "annotations.feather"
TARGETS = {"MBON11": {"L": 10704, "R": 11402}, "PPL101": {"L": 11900, "R": 11327}}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def partition_candidates(graph_indices: np.ndarray, size: int = 32, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Partition a precomputed candidate pool without consulting outcomes."""

    values = np.sort(np.asarray(graph_indices, dtype=np.int32))
    if values.ndim != 1 or len(np.unique(values)) != len(values):
        raise ValueError("candidate graph indices must be a unique one-dimensional array")
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise ValueError("cue size must be a positive integer")
    if len(values) < size * 2:
        raise ValueError(f"candidate pool has {len(values)} nodes; need {size * 2}")
    rng = np.random.default_rng(seed)
    order = rng.permutation(values)
    return np.sort(order[:size]), np.sort(order[size:size * 2])


def _annotation_record(row: dict) -> dict:
    return {
        "body_id": int(row["bodyId"]),
        "type": None if row.get("type") is None else str(row["type"]),
        "instance": None if row.get("instance") is None else str(row["instance"]),
        "soma_side": None if row.get("somaSide") is None else str(row["somaSide"]),
        "root_side": None if row.get("rootSide") is None else str(row["rootSide"]),
        "superclass": None if row.get("superclass") is None else str(row["superclass"]),
    }


def inspect(graph_path: Path = GRAPH, annotations_path: Path = ANNOTATIONS, cue_size: int = 32,
            seed: int = 0) -> dict:
    with np.load(graph_path, allow_pickle=False) as loaded:
        graph = {name: loaded[name] for name in loaded.files}
    required = {"ptr", "post", "weight", "ids"}
    if not required.issubset(graph):
        raise ValueError(f"graph is missing arrays: {sorted(required - set(graph))}")
    ptr = graph["ptr"]
    post = graph["post"]
    weight = graph["weight"]
    ids = graph["ids"]
    if ptr.dtype != np.int64 or post.dtype != np.int32 or weight.dtype != np.float32 or ids.dtype != np.int64:
        raise ValueError("graph arrays have unexpected dtypes")
    if ptr.ndim != 1 or post.ndim != 1 or weight.ndim != 1 or ids.ndim != 1 or len(ptr) != len(ids) + 1:
        raise ValueError("graph CSR arrays have inconsistent shapes")
    if ptr[0] != 0 or ptr[-1] != len(post) or len(weight) != len(post) or np.any(np.diff(ptr) < 0):
        raise ValueError("graph CSR structure is invalid")
    id_to_index = {int(value): index for index, value in enumerate(ids)}
    if len(id_to_index) != len(ids):
        raise ValueError("graph neuron IDs are not unique")

    table = feather.read_table(annotations_path, columns=["bodyId", "type", "instance", "somaSide", "rootSide", "superclass"])
    annotations = {_annotation_record(row) ["body_id"]: _annotation_record(row)
                   for row in table.to_pylist()}

    selected = {}
    for kind, sides in TARGETS.items():
        for side, body_id in sides.items():
            if body_id not in id_to_index or body_id not in annotations:
                raise ValueError(f"required {kind} {side} body ID {body_id} is absent")
            record = annotations[body_id]
            if record["type"] != kind or record["soma_side"] != side:
                raise ValueError(f"annotation identity mismatch for {kind} {side} {body_id}: {record}")
            selected[(kind, side)] = {**record, "graph_index": id_to_index[body_id]}

    candidate_edges: list[dict] = []
    excluded_edges: list[dict] = []
    eligible_sources: dict[int, dict] = {}
    exclusion_counts: dict[str, int] = {}

    for side in ("L", "R"):
        target = selected[("MBON11", side)]
        target_index = target["graph_index"]
        edge_indices = np.flatnonzero(post == target_index)
        source_indices = np.searchsorted(ptr, edge_indices, side="right") - 1
        for edge_index, source_index in zip(edge_indices.tolist(), source_indices.tolist()):
            source_id = int(ids[source_index])
            source = annotations.get(source_id)
            source_type = source["type"] if source else None
            source_side = source["soma_side"] if source else None
            is_kcg = isinstance(source_type, str) and source_type.startswith("KCg")
            category = "eligible"
            if not is_kcg:
                category = "other_type_missing_annotation" if source is None else (
                    "other_kc_same_side" if isinstance(source_type, str) and source_type.startswith("KC") and source_side == side
                    else "other_kc_cross_side" if isinstance(source_type, str) and source_type.startswith("KC")
                    else "other_type_same_side" if source_side == side else "other_type_cross_side")
            elif source_side != side:
                category = "kcg_cross_side"
            elif float(weight[edge_index]) <= 0:
                category = "kcg_nonpositive"
            edge = {
                "edge_index": int(edge_index), "source_graph_index": int(source_index),
                "source_id": source_id, "target_graph_index": int(target_index),
                "target_id": int(ids[target_index]), "target_side": side,
                "weight": float(weight[edge_index]), "category": category,
                "source": source,
            }
            if category == "eligible":
                candidate_edges.append(edge)
                item = eligible_sources.setdefault(source_id, {
                    "source_id": source_id, "source_graph_index": int(source_index),
                    "source": source, "mbon_sides": [], "edge_indices": [], "weights": [],
                })
                if side not in item["mbon_sides"]:
                    item["mbon_sides"].append(side)
                item["edge_indices"].append(int(edge_index))
                item["weights"].append(float(weight[edge_index]))
            else:
                excluded_edges.append(edge)
                exclusion_counts[category] = exclusion_counts.get(category, 0) + 1

    candidate_graph_indices = np.array(sorted(item["source_graph_index"] for item in eligible_sources.values()), dtype=np.int32)
    cue_a, cue_b = partition_candidates(candidate_graph_indices, size=cue_size, seed=seed)
    cue_a_set, cue_b_set = set(cue_a.tolist()), set(cue_b.tolist())

    # Teacher adjacency is reported in both directions and restricted only for
    # the candidate pool.  It does not imply compartment localization.
    teacher_edges: list[dict] = []
    teacher_indices = {selected[("PPL101", side)]["graph_index"]: side for side in ("L", "R")}
    candidate_set = set(candidate_graph_indices.tolist())
    for teacher_index, teacher_side in teacher_indices.items():
        for edge_index in range(int(ptr[teacher_index]), int(ptr[teacher_index + 1])):
            target_index = int(post[edge_index])
            if target_index in candidate_set:
                teacher_edges.append({"direction": "teacher_to_candidate", "teacher_side": teacher_side,
                                      "edge_index": edge_index, "source_graph_index": teacher_index,
                                      "target_graph_index": target_index, "target_id": int(ids[target_index]),
                                      "weight": float(weight[edge_index])})
    for candidate_index in sorted(candidate_set):
        source_id = int(ids[candidate_index])
        source_side = eligible_sources[source_id]["source"].get("soma_side")
        for edge_index in range(int(ptr[candidate_index]), int(ptr[candidate_index + 1])):
            target_index = int(post[edge_index])
            if target_index in teacher_indices:
                teacher_side = teacher_indices[target_index]
                teacher_edges.append({"direction": "candidate_to_teacher", "teacher_side": teacher_side,
                                      "edge_index": edge_index, "source_graph_index": candidate_index,
                                      "source_id": source_id, "source_side": source_side,
                                      "target_graph_index": target_index, "target_id": int(ids[target_index]),
                                      "weight": float(weight[edge_index])})

    edge_arrays = {
        "edge_index": np.array([e["edge_index"] for e in candidate_edges], dtype=np.int64),
        "source_graph_index": np.array([e["source_graph_index"] for e in candidate_edges], dtype=np.int32),
        "source_id": np.array([e["source_id"] for e in candidate_edges], dtype=np.int64),
        "target_graph_index": np.array([e["target_graph_index"] for e in candidate_edges], dtype=np.int32),
        "target_id": np.array([e["target_id"] for e in candidate_edges], dtype=np.int64),
        "weight": np.array([e["weight"] for e in candidate_edges], dtype=np.float32),
    }
    teacher_arrays = {
        "edge_index": np.array([e["edge_index"] for e in teacher_edges], dtype=np.int64),
        "direction_code": np.array([0 if e["direction"] == "teacher_to_candidate" else 1 for e in teacher_edges], dtype=np.int8),
        "source_graph_index": np.array([e["source_graph_index"] for e in teacher_edges], dtype=np.int32),
        "target_graph_index": np.array([e["target_graph_index"] for e in teacher_edges], dtype=np.int32),
        "weight": np.array([e["weight"] for e in teacher_edges], dtype=np.float32),
    }
    return {
        "schema": "flybrain.conditioning_circuit_inspection.v1",
        "selection": "KCg* annotation, same somaSide as MBON11 target, positive retained CSR edge; candidate partition is seed-0 only and precedes outcomes",
        "boundary": "Candidate neuron-pair approximation. Names and adjacency do not establish compartments, receptor localization, physiological equivalence, or learning efficacy.",
        "graph": {"path": str(graph_path), "sha256": sha256_file(graph_path), "neurons": int(len(ids)), "edges": int(len(post)),
                  "dtype": {name: str(graph[name].dtype) for name in ("ptr", "post", "weight", "ids")}},
        "annotations": {"path": str(annotations_path), "sha256": sha256_file(annotations_path), "rows": len(annotations)},
        "targets": {kind: {side: selected[(kind, side)] for side in sides} for kind, sides in TARGETS.items()},
        "candidate_pool": {"unique_sources": len(eligible_sources), "positive_edges": len(candidate_edges),
                           "sources": list(sorted(eligible_sources.values(), key=lambda item: item["source_graph_index"]))},
        "excluded_afferent_edge_counts": exclusion_counts,
        "excluded_afferent_edges": excluded_edges,
        "teacher_adjacency": {"edge_count": len(teacher_edges), "edges": teacher_edges,
                              "direction_code": {"0": "teacher_to_candidate", "1": "candidate_to_teacher"}},
        "cue_partition": {"seed": seed, "cue_size": cue_size, "method": "default_rng(seed) permutation of sorted eligible graph indices; first two equal blocks; no outcomes observed",
                          "cue_a_graph_indices": cue_a.tolist(), "cue_b_graph_indices": cue_b.tolist()},
        "arrays": {"candidate_edges": "eligible_edges.npz", "cue_nodes": "cue_nodes.npz", "teacher_adjacency": "teacher_adjacency.npz"},
        "_arrays": {"eligible_edges": edge_arrays, "cue_nodes": {"cue_a_graph_indices": cue_a, "cue_b_graph_indices": cue_b,
                                                                      "eligible_graph_indices": candidate_graph_indices},
                    "teacher_adjacency": teacher_arrays},
    }


def write_run(result: dict, output: Path) -> Path:
    if output.exists():
        raise FileExistsError(f"output run directory already exists: {output}")
    output.mkdir(parents=True, exist_ok=False)
    arrays = result.pop("_arrays")
    np.savez(output / "eligible_edges.npz", **arrays["eligible_edges"])
    np.savez(output / "cue_nodes.npz", **arrays["cue_nodes"])
    np.savez(output / "teacher_adjacency.npz", **arrays["teacher_adjacency"])
    result["files_sha256"] = {name: sha256_file(output / name) for name in ("eligible_edges.npz", "cue_nodes.npz", "teacher_adjacency.npz")}
    result["script_sha256"] = sha256_file(Path(__file__).resolve())
    (output / "manifest.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", type=Path, default=GRAPH)
    parser.add_argument("--annotations", type=Path, default=ANNOTATIONS)
    parser.add_argument("--cue-size", type=int, default=32)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    output = args.output or ROOT / "outputs" / "conditioning-circuit" / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8]
    )
    result = inspect(args.graph.resolve(), args.annotations.resolve(), args.cue_size, args.seed)
    write_run(result, output.resolve())
    print(json.dumps({"status": "pass", "output": str(output.resolve()),
                      "candidate_sources": result["candidate_pool"]["unique_sources"],
                      "positive_edges": result["candidate_pool"]["positive_edges"],
                      "teacher_edges": result["teacher_adjacency"]["edge_count"],
                      "cue_size": args.cue_size}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
