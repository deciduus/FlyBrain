"""Apply a declared olfactory-route brain configuration to a fresh NativeBrain.

The configuration plans live in benchmarks/olfactory-route-*.json and are read
by scripts/probe_olfactory_route.py; this module lets other probes build the
same brain from the same plan and the same rule functions, so no configuration
is ever re-typed.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.damped import Damping


def _rules():
    from scripts.probe_olfactory_route import (adaptation_by_class, electrical_eln_to_eln_edges, electrical_eln_to_pn_edges,
                                               gap_junction_pairs, load_annotations, modulator_edges, orn_outgoing_edges,
                                               pn_to_eln_edges, slow_inhibition_edges, audited_edge_sets)
    return (electrical_eln_to_eln_edges, electrical_eln_to_pn_edges, gap_junction_pairs, load_annotations,
            slow_inhibition_edges, modulator_edges, adaptation_by_class, orn_outgoing_edges, pn_to_eln_edges, audited_edge_sets)


def configure_brain(plan: dict[str, Any], model: Any, graph_path: Path, *, damping_class: type = Damping) -> tuple[Damping, dict[str, Any]]:
    """Apply weight rules, damping, gap coupling and slow inhibition from a plan to ``model``.

    Returns the Damping object that must be used to step the brain, and a record
    of what was applied (edge counts, parameters). ``damping_class`` selects the
    kernel wrapper (the CPU Damping by default; DampingGPU steps the same model
    on the GPU with the same declarations). Sign variants other than
    ``source`` and weight scales other than 1.0 are rejected here on purpose: the
    declared configuration uses neither.
    """
    eln_eln_rule, eln_pn_rule, gap_rule, load_annotations, slow_rule, mod_rule, adapt_rule, orn_out_rule, pn_eln_rule, audited_rule = _rules()
    sign_variant = plan.get("sign_variant", "source")
    if sign_variant not in ("source", "unclear_alln_negative") or list(plan.get("weight_scales", [1.0])) != [1.0]:
        raise ValueError("configure_brain supports source signs or unclear_alln_negative, and weight scale 1.0")
    if plan.get("damping") is None:
        raise ValueError("configuration plan has no damping block")
    ids = np.asarray(model.ids)
    graph = np.load(graph_path)
    ptr, post = graph["ptr"], graph["post"]
    types, _, classes = load_annotations(ROOT, ids)
    record: dict[str, Any] = {"plan_keys": sorted(plan)}
    if sign_variant == "unclear_alln_negative":
        import pyarrow.feather as feather
        from doom.transmitters import transmitter_signs
        nt_frame = feather.read_table(ROOT / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
        consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"]
        _, uncertain = transmitter_signs(consensus)
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        flip = np.flatnonzero((uncertain & (classes == "ALLN"))[sources])
        if not np.all(model.weight[flip] > 0):
            raise ValueError("unclear-LN edges are expected to be positive in the source graph")
        model.weight[flip] *= np.float32(-1.0)
        record["sign_variant"] = {"name": sign_variant, "flipped_edges": int(len(flip))}
    edge_rule = plan.get("edge_rule")
    if edge_rule is not None:
        weight = float(edge_rule["weight"]) if isinstance(edge_rule, dict) else 0.0
        name = edge_rule["name"] if isinstance(edge_rule, dict) else edge_rule
        if name != "eln_to_pn_electrical":
            raise ValueError("unsupported edge_rule")
        edges = eln_pn_rule(ROOT, ids, ptr, post, classes)
        model.weight[edges] = np.float32(weight)
        record["eln_to_pn"] = {"edges": int(len(edges)), "weight": weight}
    if plan.get("eln_to_eln_weight") is not None:
        edges = eln_eln_rule(ROOT, ids, ptr, post, classes)
        model.weight[edges] = np.float32(float(plan["eln_to_eln_weight"]))
        record["eln_to_eln"] = {"edges": int(len(edges)), "weight": float(plan["eln_to_eln_weight"])}
    if plan.get("pn_to_eln_weight") is not None:
        edges = pn_eln_rule(ROOT, ids, ptr, post, classes)
        model.weight[edges] = np.float32(float(plan["pn_to_eln_weight"]))
        record["pn_to_eln"] = {"edges": int(len(edges)), "weight": float(plan["pn_to_eln_weight"])}
    if plan.get("audited_edges"):
        sets = audited_rule(ROOT, ids, ptr, post, classes, types)
        record["audited_edges"] = {}
        for key, value in plan["audited_edges"].items():
            model.weight[sets[key]] = np.float32(float(value))
            record["audited_edges"][key] = {"edges": int(len(sets[key])), "weight": float(value)}
    if plan.get("apl_fast_weight_zero"):
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        edges = np.flatnonzero((types == "APL")[sources])
        model.weight[edges] = np.float32(0.0)
        record["apl_fast_weight_zero"] = {"edges": int(len(edges))}
    if plan.get("modulator_fast_weight_zero"):
        edges = mod_rule(ROOT, ids, ptr)
        model.weight[edges] = np.float32(0.0)
        record["modulator_fast_weight_zero"] = {"edges": int(len(edges))}
    if plan.get("orn_pn_uniform_mv") is not None:
        sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
        edges = np.flatnonzero((classes == "olfactory")[sources] & (classes == "ALPN")[post])
        v = np.float32(float(plan["orn_pn_uniform_mv"]))
        model.weight[edges] = np.where(model.weight[edges] > 0, v, model.weight[edges])
        record["orn_pn_uniform_mv"] = {"edges": int(len(edges)), "weight": float(v)}
    if plan.get("afferent_input_zero") is not None:
        spec = plan["afferent_input_zero"]
        sel = np.isin(classes, list(spec.get('classes', [])))
        if spec.get('superclasses'):
            import pyarrow.feather as _feather
            _frame = _feather.read_table(ROOT / '.runtime/brain/data/annotations.feather').to_pandas().set_index('bodyId').reindex(ids)
            sel |= np.isin(_frame['superclass'].fillna('').astype(str).to_numpy(), list(spec['superclasses']))
        edges = np.flatnonzero(sel[post])
        model.weight[edges] = np.float32(0.0)
        record["afferent_input_zero"] = {"classes": list(spec.get("classes", [])), "superclasses": list(spec.get("superclasses", [])),
                                         "cells": int(sel.sum()), "edges": int(len(edges))}
    damping = damping_class(model, **plan["damping"])  # Damping, or flybrain.damped_gpu.DampingGPU (same interface)
    if plan.get("gap_coupling") is not None:
        arrays = gap_rule(ROOT, ids, ptr, post, classes, plan["gap_coupling"])
        record["gap"] = damping.set_gap_junctions(*arrays)
    if plan.get("slow_inhibition") is not None:
        edges = slow_rule(ROOT, ids, ptr, post, classes)
        record["slow_inhibition"] = damping.set_slow_inhibition(edges, float(plan["slow_inhibition"]["fraction"]),
                                                                float(plan["slow_inhibition"]["tau_ms"]))
    if plan.get("adaptation_by_class") is not None:
        record["adaptation_by_class"] = damping.set_adaptation_per_cell(adapt_rule(ROOT, ids, classes, plan["adaptation_by_class"]))
    if plan.get("inhibitory_floor_mv") is not None:
        record["inhibitory_floor"] = damping.set_inhibitory_floor(float(plan["inhibitory_floor_mv"]))
    if plan.get("slow_conductance_per_unit") is not None:
        record["slow_conductance"] = damping.set_slow_conductance(float(plan["slow_conductance_per_unit"]))
    if plan.get("slow_conductance_max") is not None:
        record["slow_conductance_max"] = damping.set_slow_conductance_cap(float(plan["slow_conductance_max"]))
    if plan.get("graded_cells") is not None:
        gp = plan["graded_cells"]
        record["graded_cells"] = damping.set_graded_cells(np.flatnonzero(np.isin(types, gp["types"])), float(gp["rate_per_unit_per_ms"]))
    if plan.get("presynaptic_inhibition") is not None:
        ps = plan["presynaptic_inhibition"]
        record["presynaptic_inhibition"] = damping.set_presynaptic_inhibition(
            orn_out_rule(ids, ptr, classes), np.flatnonzero(classes == "ALLN"), l_half_hz=float(ps["l_half_hz"]),
            f_min=float(ps.get("f_min", 0.25)), tau_rise_ms=float(ps.get("tau_rise_ms", 25.0)),
            tau_decay_ms=float(ps.get("tau_decay_ms", 1500.0)))
    record["damping"] = damping.parameters()
    return damping, record


def load_configuration(path: Path) -> dict[str, Any]:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    if plan.get("schema") != "flybrain.olfactory_route_probe.v1":
        raise ValueError("configuration must be an olfactory-route plan")
    return plan
