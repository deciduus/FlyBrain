"""Apply a declared olfactory-route brain configuration to a fresh NativeBrain.

The configuration plans live in benchmarks/olfactory-route-*.json and are read
by scripts/probe_olfactory_route.py; this module lets other probes build the
same brain from the same plan and the same rule functions, so no configuration
is ever re-typed.

The rule functions select edge and cell index sets from the plan, the graph and
the annotation tables; those sets depend on nothing else, so they are computed
once and cached under .runtime/brain/derived/config-cache/<sha256>.npz, keyed by
the plan text, the graph, both annotation files and the rule source files.
``configure_brain`` applies the cached sets in the same order the rules were
applied before the cache existed (tests/test_memory_diet_parity.py holds the
two paths to identical spike counts and records).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.brain_probe import file_sha256
from flybrain.damped import Damping

CONFIG_CACHE = ROOT / ".runtime/brain/derived/config-cache"
ANNOTATIONS = ROOT / ".runtime/brain/data/annotations.feather"
NEUROTRANSMITTERS = ROOT / ".runtime/brain/data/neurotransmitters.feather"
RULE_SOURCES = (ROOT / "scripts/probe_olfactory_route.py", Path(__file__).resolve())
CACHE_SCHEMA = "flybrain.configuration_edge_sets.v1"


def _rules():
    from scripts.probe_olfactory_route import (adaptation_by_class, electrical_eln_to_eln_edges, electrical_eln_to_pn_edges,
                                               gap_junction_pairs, load_annotations, modulator_edges, orn_outgoing_edges,
                                               pn_to_eln_edges, slow_inhibition_edges, audited_edge_sets)
    return (electrical_eln_to_eln_edges, electrical_eln_to_pn_edges, gap_junction_pairs, load_annotations,
            slow_inhibition_edges, modulator_edges, adaptation_by_class, orn_outgoing_edges, pn_to_eln_edges, audited_edge_sets)


def _validate_plan(plan: dict[str, Any]) -> None:
    sign_variant = plan.get("sign_variant", "source")
    if sign_variant not in ("source", "unclear_alln_negative") or list(plan.get("weight_scales", [1.0])) != [1.0]:
        raise ValueError("configure_brain supports source signs or unclear_alln_negative, and weight scale 1.0")
    if plan.get("damping") is None:
        raise ValueError("configuration plan has no damping block")
    edge_rule = plan.get("edge_rule")
    if edge_rule is not None:
        name = edge_rule["name"] if isinstance(edge_rule, dict) else edge_rule
        if name != "eln_to_pn_electrical":
            raise ValueError("unsupported edge_rule")


def compute_edge_sets(plan: dict[str, Any], ids: np.ndarray, ptr: np.ndarray, post: np.ndarray) -> dict[str, np.ndarray]:
    """Every index set configure_brain applies, from the rule functions, in their declared order."""
    eln_eln_rule, eln_pn_rule, gap_rule, load_annotations, slow_rule, mod_rule, adapt_rule, orn_out_rule, pn_eln_rule, audited_rule = _rules()
    _validate_plan(plan)
    ids = np.asarray(ids)
    types, _, classes = load_annotations(ROOT, ids)
    sets: dict[str, np.ndarray] = {}
    if plan.get("sign_variant", "source") == "unclear_alln_negative":
        import pyarrow.feather as feather
        from doom.transmitters import transmitter_signs
        nt_frame = feather.read_table(NEUROTRANSMITTERS).to_pandas()
        consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"]
        _, uncertain = transmitter_signs(consensus)
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        sets["flip"] = np.flatnonzero((uncertain & (classes == "ALLN"))[sources])
        del sources, nt_frame, consensus
    if plan.get("edge_rule") is not None:
        sets["eln_to_pn"] = eln_pn_rule(ROOT, ids, ptr, post, classes)
    if plan.get("eln_to_eln_weight") is not None:
        sets["eln_to_eln"] = eln_eln_rule(ROOT, ids, ptr, post, classes)
    if plan.get("pn_to_eln_weight") is not None:
        sets["pn_to_eln"] = pn_eln_rule(ROOT, ids, ptr, post, classes)
    if plan.get("audited_edges"):
        audited = audited_rule(ROOT, ids, ptr, post, classes, types)
        for key in plan["audited_edges"]:
            sets[f"audited/{key}"] = audited[key]
        del audited
    if plan.get("apl_fast_weight_zero"):
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        sets["apl"] = np.flatnonzero((types == "APL")[sources])
        del sources
    if plan.get("modulator_fast_weight_zero"):
        sets["modulator"] = mod_rule(ROOT, ids, ptr)
    if plan.get("orn_pn_uniform_mv") is not None:
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        sets["orn_pn"] = np.flatnonzero((classes == "olfactory")[sources] & (classes == "ALPN")[post])
        del sources
    if plan.get("afferent_input_zero") is not None:
        spec = plan["afferent_input_zero"]
        sel = np.isin(classes, list(spec.get('classes', [])))
        if spec.get('superclasses'):
            import pyarrow.feather as _feather
            _frame = _feather.read_table(ANNOTATIONS).to_pandas().set_index('bodyId').reindex(ids)
            sel |= np.isin(_frame['superclass'].fillna('').astype(str).to_numpy(), list(spec['superclasses']))
            del _frame
        sets["afferent"] = np.flatnonzero(sel[post])
        sets["afferent_cells"] = np.asarray(int(sel.sum()), dtype=np.int64)
    if plan.get("gap_coupling") is not None:
        source, target, coefficient = gap_rule(ROOT, ids, ptr, post, classes, plan["gap_coupling"])
        sets["gap_source"], sets["gap_target"], sets["gap_coefficient"] = source, target, coefficient
    if plan.get("slow_inhibition") is not None:
        sets["slow"] = slow_rule(ROOT, ids, ptr, post, classes)
    if plan.get("adaptation_by_class") is not None:
        sets["adaptation"] = adapt_rule(ROOT, ids, classes, plan["adaptation_by_class"])
    if plan.get("graded_cells") is not None:
        sets["graded"] = np.flatnonzero(np.isin(types, plan["graded_cells"]["types"]))
    if plan.get("presynaptic_inhibition") is not None:
        sets["presyn_edges"] = orn_out_rule(ids, ptr, classes)
        sets["presyn_cells"] = np.flatnonzero(classes == "ALLN")
    return {key: np.ascontiguousarray(value) for key, value in sets.items()}


def edge_set_key(plan: dict[str, Any], graph_sha256: str) -> str:
    digest = hashlib.sha256()
    digest.update(CACHE_SCHEMA.encode("ascii"))
    digest.update(json.dumps(plan, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    digest.update(graph_sha256.encode("ascii"))
    for path in (ANNOTATIONS, NEUROTRANSMITTERS, *RULE_SOURCES):
        digest.update(file_sha256(path).encode("ascii"))
    return digest.hexdigest()


def cached_edge_sets(plan: dict[str, Any], graph_sha256: str, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray) -> tuple[dict[str, np.ndarray], Path]:
    """Load the plan's index sets from the cache, computing and storing them on first use."""
    key = edge_set_key(plan, graph_sha256)
    path = CONFIG_CACHE / f"{key}.npz"
    if not path.is_file():
        sets = compute_edge_sets(plan, ids, ptr, post)
        CONFIG_CACHE.mkdir(parents=True, exist_ok=True)
        handle, staging = tempfile.mkstemp(prefix=key[:16] + ".", suffix=".tmp", dir=CONFIG_CACHE)
        try:
            with os.fdopen(handle, "wb") as stream:
                np.savez(stream, **sets)
            try:
                os.replace(staging, path)
            except OSError:
                if not path.is_file():  # nobody else published the same key concurrently
                    raise
        finally:
            if os.path.exists(staging):
                os.remove(staging)
    with np.load(path, allow_pickle=False) as saved:
        return {name: saved[name] for name in saved.files}, path


def _graph_sha256(model: Any, graph_path: Path) -> str:
    shared = getattr(model, "shared_graph_sha256", None)
    return str(shared) if shared else file_sha256(Path(graph_path))


def configure_brain(plan: dict[str, Any], model: Any, graph_path: Path, *, damping_class: type = Damping,
                    cache: bool = True) -> tuple[Damping, dict[str, Any]]:
    """Apply weight rules, damping, gap coupling and slow inhibition from a plan to ``model``.

    Returns the Damping object that must be used to step the brain, and a record
    of what was applied (edge counts, parameters). ``damping_class`` selects the
    kernel wrapper (the CPU Damping by default; DampingGPU steps the same model
    on the GPU with the same declarations). Sign variants other than
    ``source`` and weight scales other than 1.0 are rejected here on purpose: the
    declared configuration uses neither. ``cache=False`` recomputes the index
    sets from the rule functions instead of reading the cache (the reference
    path of the parity test).
    """
    _validate_plan(plan)
    ids = np.asarray(model.ids)
    ptr, post = model.ptr, model.post  # the same arrays the npz holds; no second decode
    if cache:
        sets, _ = cached_edge_sets(plan, _graph_sha256(model, graph_path), ids, ptr, post)
    else:
        sets = compute_edge_sets(plan, ids, ptr, post)
    record: dict[str, Any] = {"plan_keys": sorted(plan)}
    sign_variant = plan.get("sign_variant", "source")
    if sign_variant == "unclear_alln_negative":
        flip = sets["flip"]
        if not np.all(model.weight[flip] > 0):
            raise ValueError("unclear-LN edges are expected to be positive in the source graph")
        model.weight[flip] *= np.float32(-1.0)
        record["sign_variant"] = {"name": sign_variant, "flipped_edges": int(len(flip))}
    edge_rule = plan.get("edge_rule")
    if edge_rule is not None:
        weight = float(edge_rule["weight"]) if isinstance(edge_rule, dict) else 0.0
        edges = sets["eln_to_pn"]
        model.weight[edges] = np.float32(weight)
        record["eln_to_pn"] = {"edges": int(len(edges)), "weight": weight}
    if plan.get("eln_to_eln_weight") is not None:
        edges = sets["eln_to_eln"]
        model.weight[edges] = np.float32(float(plan["eln_to_eln_weight"]))
        record["eln_to_eln"] = {"edges": int(len(edges)), "weight": float(plan["eln_to_eln_weight"])}
    if plan.get("pn_to_eln_weight") is not None:
        edges = sets["pn_to_eln"]
        model.weight[edges] = np.float32(float(plan["pn_to_eln_weight"]))
        record["pn_to_eln"] = {"edges": int(len(edges)), "weight": float(plan["pn_to_eln_weight"])}
    if plan.get("audited_edges"):
        record["audited_edges"] = {}
        for key, value in plan["audited_edges"].items():
            edges = sets[f"audited/{key}"]
            model.weight[edges] = np.float32(float(value))
            record["audited_edges"][key] = {"edges": int(len(edges)), "weight": float(value)}
    if plan.get("apl_fast_weight_zero"):
        edges = sets["apl"]
        model.weight[edges] = np.float32(0.0)
        record["apl_fast_weight_zero"] = {"edges": int(len(edges))}
    if plan.get("modulator_fast_weight_zero"):
        edges = sets["modulator"]
        model.weight[edges] = np.float32(0.0)
        record["modulator_fast_weight_zero"] = {"edges": int(len(edges))}
    if plan.get("orn_pn_uniform_mv") is not None:
        edges = sets["orn_pn"]
        v = np.float32(float(plan["orn_pn_uniform_mv"]))
        model.weight[edges] = np.where(model.weight[edges] > 0, v, model.weight[edges])
        record["orn_pn_uniform_mv"] = {"edges": int(len(edges)), "weight": float(v)}
    if plan.get("afferent_input_zero") is not None:
        spec = plan["afferent_input_zero"]
        edges = sets["afferent"]
        model.weight[edges] = np.float32(0.0)
        record["afferent_input_zero"] = {"classes": list(spec.get("classes", [])), "superclasses": list(spec.get("superclasses", [])),
                                         "cells": int(np.asarray(sets["afferent_cells"]).reshape(-1)[0]), "edges": int(len(edges))}
    damping = damping_class(model, **plan["damping"])  # Damping, or flybrain.damped_gpu.DampingGPU (same interface)
    if plan.get("gap_coupling") is not None:
        record["gap"] = damping.set_gap_junctions(sets["gap_source"], sets["gap_target"], sets["gap_coefficient"])
    if plan.get("slow_inhibition") is not None:
        record["slow_inhibition"] = damping.set_slow_inhibition(sets["slow"], float(plan["slow_inhibition"]["fraction"]),
                                                                float(plan["slow_inhibition"]["tau_ms"]))
    if plan.get("adaptation_by_class") is not None:
        record["adaptation_by_class"] = damping.set_adaptation_per_cell(sets["adaptation"])
    if plan.get("inhibitory_floor_mv") is not None:
        record["inhibitory_floor"] = damping.set_inhibitory_floor(float(plan["inhibitory_floor_mv"]))
    if plan.get("slow_conductance_per_unit") is not None:
        record["slow_conductance"] = damping.set_slow_conductance(float(plan["slow_conductance_per_unit"]))
    if plan.get("slow_conductance_max") is not None:
        record["slow_conductance_max"] = damping.set_slow_conductance_cap(float(plan["slow_conductance_max"]))
    if plan.get("graded_cells") is not None:
        gp = plan["graded_cells"]
        record["graded_cells"] = damping.set_graded_cells(sets["graded"], float(gp["rate_per_unit_per_ms"]))
    if plan.get("presynaptic_inhibition") is not None:
        ps = plan["presynaptic_inhibition"]
        record["presynaptic_inhibition"] = damping.set_presynaptic_inhibition(
            sets["presyn_edges"], sets["presyn_cells"], l_half_hz=float(ps["l_half_hz"]),
            f_min=float(ps.get("f_min", 0.25)), tau_rise_ms=float(ps.get("tau_rise_ms", 25.0)),
            tau_decay_ms=float(ps.get("tau_decay_ms", 1500.0)))
    record["damping"] = damping.parameters()
    del sets
    return damping, record


def load_configuration(path: Path) -> dict[str, Any]:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if plan.get("schema") != "flybrain.olfactory_route_probe.v1":
        raise ValueError("configuration must be an olfactory-route plan")
    return plan
