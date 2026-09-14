"""Drive the retained graph through its own olfactory door, one ORN type at a time.

Diagnosis follow-up to the cue-ignition finding. Run in .runtime/brain/venv.
No learning rule, body or observer participates. Every run is new and retained.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import gc
import json
from pathlib import Path
import sys
import time
import uuid

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.brain_probe import array_sha256, file_sha256, import_native_brain, write_json
from flybrain.conditioning import step_with_current
from flybrain.damped import Damping
from flybrain.odor_world import ReceptorIndex, pulse_current_series
from flybrain.shared_graph import load_shared_graph, lower_process_priority, make_brain
from scripts.probe_cue_ignition import windows


def current_for_isolated_rate(rate_hz: float) -> float:
    """Inverse of isolated_rate_hz for rate_hz > 0."""
    import math
    interval = 1000.0 / rate_hz - 2.2
    ratio = math.exp(interval / 20.0)
    return 7.0 * ratio / (ratio - 1.0)


def background_currents(plan: dict, n: int, types: np.ndarray, classes: np.ndarray, receptors) -> tuple[np.ndarray, dict]:
    """Declared spontaneous sensory drive: every antennal ORN gets a constant current whose isolated-cell
    rate is drawn uniformly from [low, high] Hz with a fixed seed (cells desynchronize through their
    different rates). Returns the vector and a record."""
    spec = plan.get("background_orn_rate_hz")
    vector = np.zeros(n, dtype=np.float32)
    if spec is None:
        return vector, None
    low, high, seed = float(spec["low"]), float(spec["high"]), int(spec.get("seed", 0))
    if not 0 < low <= high <= 200:
        raise ValueError("background rates must satisfy 0 < low <= high <= 200 Hz")
    antennal = np.zeros(n, dtype=bool)
    for name in receptors.types:
        antennal |= (types == name)
    cells = np.flatnonzero(antennal & (classes == "olfactory"))
    rates = np.random.default_rng(seed).uniform(low, high, size=len(cells))
    vector[cells] = np.asarray([current_for_isolated_rate(r) for r in rates], dtype=np.float32)
    return vector, {"cells": int(len(cells)), "low_hz": low, "high_hz": high, "seed": seed,
                    "mean_current": float(vector[cells].mean())}


def isolated_rate_hz(current: float) -> float:
    """Firing rate of one isolated model cell under constant current (>7)."""
    if current <= 7.0:
        return 0.0
    return 1000.0 / (2.2 + 20.0 * np.log(current / (current - 7.0)))


def schedule(plan: dict, stimulated: bool) -> np.ndarray:
    dt = plan["step_ms"]
    spans = [plan["prestimulus_ms"], plan["stimulus_ms"], plan["poststimulus_ms"], plan["late_window_ms"]]
    if any(isinstance(t, bool) or not isinstance(t, int) or t < 0 or t % dt for t in spans):
        raise ValueError("All event boundaries must be nonnegative grid-aligned integers")
    pre, stim, post = (plan[k] // dt for k in ("prestimulus_ms", "stimulus_ms", "poststimulus_ms"))
    codes = np.zeros(pre + stim + post, dtype=np.int8)
    if stimulated:
        codes[pre:pre + stim] = 1
    return codes


def load_types(root: Path, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    types, sides, _ = load_annotations(root, ids)
    return types, sides


def load_annotations(root: Path, ids: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    import pyarrow.feather as feather
    frame = feather.read_table(root / ".runtime/brain/data/annotations.feather").to_pandas()
    frame = frame.set_index("bodyId").reindex(ids)
    types = frame["type"].fillna("").astype(str).to_numpy()
    sides = frame["somaSide"].fillna("").astype(str).to_numpy()
    classes = frame["class"].fillna("").astype(str).to_numpy()
    return types, sides, classes


def electrical_eln_to_eln_edges(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Edges between cholinergic antennal-lobe local neurons (same source rule as eLN-to-PN).

    Huang et al. 2010 (doi:10.1016/j.neuron.2010.08.025) Figure 4: reciprocal eLN-eLN
    coupling with similar coupling ratios in both directions (about 0.025) and a
    spike-triggered postsynaptic response of about 0.5 to 1.2 mV that begins before
    the presynaptic spike, i.e. largely electrical.
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    eln = (classes == "ALLN") & (consensus == "acetylcholine")
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero(eln[sources] & eln[post])


def gap_junction_pairs(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray,
                       coupling: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Symmetric subthreshold coupling between anatomically connected cell pairs.

    coupling keys: eln_to_pn (coefficient seen by the PN), pn_to_eln (seen by the
    eLN), eln_to_eln (both directions). One coefficient per connected pair, not per
    contact: a coupling ratio is a pair measurement (Yaksi & Wilson 2010 Fig. 4C/4F;
    Huang et al. 2010 Fig. 4D).
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    eln = (classes == "ALLN") & (consensus == "acetylcholine")
    pn = classes == "ALPN"
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    src_list, dst_list, coef_list = [], [], []
    def add(mask, coefficient):
        if coefficient is None or coefficient <= 0:
            return
        pairs = np.unique(np.stack((sources[mask], post[mask]), axis=1), axis=0)
        src_list.append(pairs[:, 0]); dst_list.append(pairs[:, 1]); coef_list.append(np.full(len(pairs), coefficient))
    add(eln[sources] & pn[post], coupling.get("eln_to_pn"))          # PN receives c*(v_eLN - v_PN)
    add(pn[sources] & eln[post], coupling.get("pn_to_eln"))          # eLN receives c*(v_PN - v_eLN)
    add(eln[sources] & eln[post], coupling.get("eln_to_eln"))        # both directions via anatomical edges
    if not src_list:
        raise ValueError("gap coupling declared but no pairs selected")
    return np.concatenate(src_list), np.concatenate(dst_list), np.concatenate(coef_list)


def modulator_edges(root: Path, ids: np.ndarray, ptr: np.ndarray) -> np.ndarray:
    """Outgoing edges of cells whose consensus transmitter is dopamine, octopamine or serotonin.

    These act through G-protein-coupled receptors on time scales of hundreds of
    milliseconds and longer (the KC-to-MBON plasticity itself is their measured
    effect); the source proxy gives them fast excitatory weight (+1 sign). The
    declared variant sets their fast weight to zero and keeps them as teaching
    signals only.
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    modulator = np.isin(consensus, ["dopamine", "octopamine", "serotonin"])
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero(modulator[sources])


def adaptation_by_class(root: Path, ids: np.ndarray, classes: np.ndarray, table: dict) -> np.ndarray:
    """Per-neuron adaptation increments from a declared class table.

    Keys: eln (class ALLN with consensus acetylcholine), alln_other (other class
    ALLN cells), default (every other neuron). Each value is a measured or
    lower-bound increment declared in the plan.
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    values = np.full(len(ids), float(table.get("default", 0.0)), dtype=np.float32)
    alln = classes == "ALLN"
    eln = alln & (consensus == "acetylcholine")
    values[alln & ~eln] = float(table.get("alln_other", table.get("default", 0.0)))
    values[eln] = float(table.get("eln", table.get("default", 0.0)))
    return values


def pn_to_eln_edges(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Edges from class ALPN cells onto cholinergic antennal-lobe local neurons.

    Huang et al. 2010 (doi:10.1016/j.neuron.2010.08.025): a 100 ms PN step evokes about
    0.6 mV in the paired eLN, predominantly cholinergic; the source graph gives 0.72 mV
    per single PN spike on these edges.
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    eln = (classes == "ALLN") & (consensus == "acetylcholine")
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero((classes == "ALPN")[sources] & eln[post])


def audited_edge_sets(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray, types: np.ndarray) -> dict:
    """Edge sets named in docs/research/2026-09-13-al-class-pairs.md.

    pn_pn_heterotypic: PN-to-PN edges between different glomeruli (type prefix before
    the first underscore differs); paired recordings find transmission only between
    sister PNs (Kazama and Wilson 2009). glu_ln_to_pn: glutamatergic LN-to-PN edges,
    zero unitary connections in 65 pairs (Liu and Wilson 2013). eln_to_iln: cholinergic
    LN onto GABAergic LN, measured coupling far weaker than the graph (Yaksi 2010).
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    pn = classes == "ALPN"
    glom = np.array([t.split("_")[0] if t else "" for t in types])
    _, glom_code = np.unique(glom, return_inverse=True)  # integer codes: same comparison, no per-edge string array
    pn_pn = pn[sources] & pn[post]
    hetero = pn_pn & (glom_code[sources] != glom_code[post])
    ln = classes == "ALLN"
    glu_ln = ln & (consensus == "glutamate")
    eln = ln & (consensus == "acetylcholine")
    iln = ln & (consensus == "gaba")
    return {"pn_pn_heterotypic": np.flatnonzero(hetero), "pn_pn_sister": np.flatnonzero(pn_pn & ~hetero),
            "glu_ln_to_pn": np.flatnonzero(glu_ln[sources] & pn[post]), "eln_to_iln": np.flatnonzero(eln[sources] & iln[post])}


def orn_outgoing_edges(ids: np.ndarray, ptr: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """All outgoing edges of class olfactory cells (ORN terminals)."""
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero((classes == "olfactory")[sources])


def slow_inhibition_edges(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Edges from consensus-GABA cells onto class ALPN cells (the GABA-B share is measured on PNs)."""
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero((consensus == "gaba")[sources] & (classes == "ALPN")[post])


def electrical_eln_to_pn_edges(root: Path, ids: np.ndarray, ptr: np.ndarray, post: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Edges from cholinergic antennal-lobe local neurons onto antennal-lobe projection neurons.

    Rule, not a list: source class ALLN with consensus transmitter acetylcholine;
    target class ALPN. Yaksi & Wilson 2010 (doi:10.1016/j.neuron.2010.08.041) found
    this transmission unaffected by chemical blockade and abolished by a gap-junction
    mutation, so its chemical weight is set to zero in the declared variant.
    """
    import pyarrow.feather as feather
    nt_frame = feather.read_table(root / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
    consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"].fillna("missing").astype(str).to_numpy()
    eln = (classes == "ALLN") & (consensus == "acetylcholine")
    pn = classes == "ALPN"
    sources = np.repeat(np.arange(len(ids)), np.diff(ptr))
    return np.flatnonzero(eln[sources] & pn[post])


def run(plan_path: Path, output: Path) -> dict:
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if plan["schema"] != "flybrain.olfactory_route_probe.v1":
        raise ValueError("Unsupported plan")
    win = windows(plan)
    dt = plan["step_ms"]
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "protocol.json", plan)
    source = ROOT / ".runtime/brain/source"
    graph = source / "outputs/doom/malecns_v1/graph.npz"
    dll = source / "outputs/doom/libneural.dll"
    annotations = ROOT / ".runtime/brain/data/annotations.feather"
    provenance_paths = [Path(__file__).resolve(), ROOT / "scripts/probe_cue_ignition.py",
                        ROOT / "flybrain/conditioning.py", ROOT / "flybrain/damped.py",
                        ROOT / "flybrain/native/kernel_damped.cpp", plan_path, graph, dll, annotations,
                        source / "doom/native.py", source / "doom/engine.py", source / "doom/kernel.cpp"]
    provenance = {str(path.relative_to(ROOT)): file_sha256(path) for path in provenance_paths}
    write_json(output / "provenance.json", provenance)
    NativeBrain = import_native_brain(source, dll)
    lower_process_priority()
    shared = load_shared_graph(graph)  # memory-mapped read-only arrays; every condition's brain is built from it
    ids = np.asarray(shared.ids)
    n = int(shared.n)
    superclass = np.asarray(shared.superclass).astype(str)
    types, sides, classes = load_annotations(ROOT, ids)
    edge_rule = plan.get("edge_rule")
    zero_edges = np.zeros(0, dtype=np.int64)
    replacement_weight = 0.0
    if isinstance(edge_rule, dict):
        replacement_weight = float(edge_rule["weight"])
        edge_rule = edge_rule["name"]
        if not 0.0 <= replacement_weight < 100.0:
            raise ValueError("replacement weight must be in [0, 100)")
    if edge_rule is not None:
        if edge_rule != "eln_to_pn_electrical":
            raise ValueError("edge_rule must be 'eln_to_pn_electrical'")
        graph_arrays = shared.arrays
        zero_edges = electrical_eln_to_pn_edges(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes)
        if not len(zero_edges):
            raise ValueError("edge rule selected no edges")
    gap_plan = plan.get("gap_coupling")
    gap_arrays = None
    if gap_plan is not None:
        if not isinstance(gap_plan, dict) or plan.get("damping") is None:
            raise ValueError("gap_coupling requires a damping block and an object of coefficients")
        graph_arrays = shared.arrays
        gap_arrays = gap_junction_pairs(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes, gap_plan)
    slow_plan = plan.get("slow_inhibition")
    slow_edges = np.zeros(0, dtype=np.int64)
    if slow_plan is not None:
        if not isinstance(slow_plan, dict) or plan.get("damping") is None:
            raise ValueError("slow_inhibition requires a damping block and an object with fraction and tau_ms")
        graph_arrays = shared.arrays
        slow_edges = slow_inhibition_edges(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes)
    pn_eln_weight = plan.get("pn_to_eln_weight")
    pn_eln_edges = np.zeros(0, dtype=np.int64)
    if pn_eln_weight is not None:
        graph_arrays = shared.arrays
        pn_eln_edges = pn_to_eln_edges(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes)
    audited = plan.get("audited_edges")
    audited_sets = {}
    if audited is not None:
        graph_arrays = shared.arrays
        audited_sets = audited_edge_sets(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes, types)
    apl_zero = bool(plan.get("apl_fast_weight_zero", False))
    apl_edges = np.zeros(0, dtype=np.int64)
    if apl_zero:
        graph_arrays = shared.arrays
        sources_all = np.repeat(np.arange(n), np.diff(graph_arrays["ptr"]))
        apl_edges = np.flatnonzero((types == "APL")[sources_all])
    modulator_zero = bool(plan.get("modulator_fast_weight_zero", False))
    mod_edges = np.zeros(0, dtype=np.int64)
    if modulator_zero:
        graph_arrays = shared.arrays
        mod_edges = modulator_edges(ROOT, ids, graph_arrays["ptr"])
    eln_eln_weight = plan.get("eln_to_eln_weight")
    eln_eln_edges = np.zeros(0, dtype=np.int64)
    if eln_eln_weight is not None:
        eln_eln_weight = float(eln_eln_weight)
        if not 0.0 <= eln_eln_weight < 100.0:
            raise ValueError("eln_to_eln_weight must be in [0, 100)")
        graph_arrays = shared.arrays
        eln_eln_edges = electrical_eln_to_eln_edges(ROOT, ids, graph_arrays["ptr"], graph_arrays["post"], classes)
        if not len(eln_eln_edges):
            raise ValueError("eLN-to-eLN rule selected no edges")
    orn_types = sorted(t for t in np.unique(types) if t.startswith(plan["orn_prefix"]))
    if not orn_types:
        raise ValueError("No ORN types in the retained graph")
    input_model = plan.get("input_model", "constant_current")
    if input_model not in ("constant_current", "orn_transduction"):
        raise ValueError("input_model must be 'constant_current' or 'orn_transduction'")
    receptors = ReceptorIndex.from_annotations(ROOT) if input_model == "orn_transduction" else None
    skipped = []
    if receptors is not None:
        skipped = [t for t in orn_types if t not in receptors.types]
        orn_types = [t for t in orn_types if t in receptors.types]
    stride = int(plan.get("orn_type_stride", 1))
    if stride < 1:
        raise ValueError("orn_type_stride must be positive")
    orn_types = orn_types[::stride]
    scales = [float(x) for x in plan.get("weight_scales", [1.0])]
    if any(not (0.0 < x <= 1.0) for x in scales) or len(set(scales)) != len(scales):
        raise ValueError("weight_scales must be unique values in (0, 1]")
    damping_plan = plan.get("damping")
    if damping_plan is not None and not isinstance(damping_plan, dict):
        raise ValueError("damping must be an object of Damping keyword parameters")
    sign_variant = plan.get("sign_variant", "source")
    if sign_variant not in ("source", "ambiguous_negative", "unclear_alln_negative"):
        raise ValueError("sign_variant must be 'source', 'ambiguous_negative' or 'unclear_alln_negative'")
    flip_edges = np.zeros(0, dtype=np.int64)
    if sign_variant == "unclear_alln_negative":
        # Literature prior for one class only: antennal-lobe local neurons without a
        # single fast transmitter prediction are treated as inhibitory (Okada 2009,
        # Seki 2010: AL local neurons are predominantly GABAergic, then glutamatergic).
        import pyarrow.feather as feather
        from doom.transmitters import transmitter_signs
        nt_frame = feather.read_table(ROOT / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
        consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"]
        _, uncertain = transmitter_signs(consensus)
        _, _, classes_for_sign = load_annotations(ROOT, ids)
        graph_arrays = shared.arrays
        edge_sources = np.repeat(np.arange(n), np.diff(graph_arrays["ptr"]))
        flip_edges = np.flatnonzero((uncertain & (classes_for_sign == "ALLN"))[edge_sources])
        if not np.all(graph_arrays["weight"][flip_edges] > 0):
            raise ValueError("Unclear-LN edges are expected to be positive in the source graph")
    if sign_variant == "ambiguous_negative":
        # The source's own declared sensitivity: cells with no single fast transmitter
        # (unclear, missing, modulator-only, conflicting) carry sign -1 instead of +1.
        import pyarrow.feather as feather
        from doom.transmitters import transmitter_signs
        nt_frame = feather.read_table(ROOT / ".runtime/brain/data/neurotransmitters.feather").to_pandas()
        consensus = nt_frame.set_index("body").reindex(ids)["consensus_nt"]
        _, uncertain = transmitter_signs(consensus)
        graph_arrays = shared.arrays
        edge_sources = np.repeat(np.arange(n), np.diff(graph_arrays["ptr"]))
        flip_edges = np.flatnonzero(uncertain[edge_sources])
        if not np.all(graph_arrays["weight"][flip_edges] > 0):
            raise ValueError("Ambiguous-source edges are expected to be positive in the source graph")
    kc = np.flatnonzero(np.char.startswith(types.astype(str), plan["kc_prefix"]))
    readouts = {}
    for name in plan["readout_types"]:
        for index in np.flatnonzero(types == name):
            readouts[f"{name}_{sides[index] or 'unknown'}"] = int(index)
    if len(readouts) != 2 * len(plan["readout_types"]):
        raise ValueError("Expected one left and one right cell per readout type")
    selected = np.concatenate((kc, np.asarray(list(readouts.values()), dtype=np.int64))).astype(np.int64)
    readout_cols = {name: len(kc) + i for i, name in enumerate(readouts)}
    background, background_record = background_currents(plan, n, types, classes, receptors) if receptors is not None else (np.zeros(n, dtype=np.float32), None)
    conditions = [{"name": "silence", "orn_type": None, "scale": 1.0}]
    for scale in scales:
        tag = "" if scale == 1.0 else f"@w{scale:g}"
        conditions += [{"name": t + tag, "orn_type": t, "scale": scale} for t in orn_types]
    current = float(plan["stimulus_current"])
    result = {"schema": "flybrain.olfactory_route_result.v1", "status": "running", "boundary": plan["boundary"],
              "selection_rule": plan["selection_rule"], "stimulus_current": current,
              "isolated_cell_rate_hz": float(isolated_rate_hz(current)),
              "windows_ms": {k: [v[0] * dt, v[1] * dt] for k, v in win.items()},
              "kc_cells_total": int(len(kc)), "weight_scales": scales, "orn_type_stride": stride,
              "sign_variant": sign_variant, "flipped_edges": int(len(flip_edges)), "damping": damping_plan,
              "background": background_record,
              "edge_rule": edge_rule, "edge_rule_replacement_weight": replacement_weight, "zeroed_edges": int(len(zero_edges)),
              "eln_to_eln_weight": eln_eln_weight, "eln_to_eln_edges": int(len(eln_eln_edges)),
              "gap_coupling": gap_plan, "gap_pairs": int(len(gap_arrays[0])) if gap_arrays is not None else 0,
              "slow_inhibition": slow_plan, "slow_edges": int(len(slow_edges)),
              "modulator_fast_weight_zero": modulator_zero, "modulator_edges": int(len(mod_edges)),
              "pn_to_eln_weight": pn_eln_weight, "pn_to_eln_edges": int(len(pn_eln_edges)),
              "audited_edges": audited, "audited_edge_counts": {k: int(len(v)) for k, v in audited_sets.items()},
              "apl_fast_weight_zero": apl_zero, "apl_edges": int(len(apl_edges)),
              "zeroed_weight_units": float(np.abs(shared.weight[zero_edges]).sum()) if len(zero_edges) else 0.0,
              "ambiguous_source_cells": int(len(np.unique(np.repeat(np.arange(n), np.diff(shared.ptr))[flip_edges]))) if len(flip_edges) else 0, "readouts": {k: int(ids[v]) for k, v in readouts.items()},
              "orn_types": orn_types, "input_model": input_model,
              "skipped_non_antennal_types": skipped if receptors is not None else [],
              "conditions": {}, "provenance": provenance}
    write_json(output / "run.json", result)
    started = time.perf_counter()
    for arm in conditions:
        name = arm["name"]
        stimulated = arm["orn_type"] is not None
        cells = np.flatnonzero(types == arm["orn_type"]) if stimulated else np.zeros(0, dtype=np.int64)
        currents = np.zeros((2, n), dtype=np.float32)
        currents[1, cells] = current
        codes = schedule(plan, stimulated)
        series = None
        if stimulated and receptors is not None:
            series, series_record = pulse_current_series(
                receptors, arm["orn_type"], float(plan["prestimulus_ms"]), float(plan["stimulus_ms"]),
                float(plan["peak_rate_hz"]), float(dt), tail_ms=float(plan["poststimulus_ms"]))
            if len(series) != len(codes):
                raise ValueError("pulse series length does not match the schedule")
        model = make_brain(NativeBrain, shared)
        if len(flip_edges):
            model.weight[flip_edges] *= np.float32(-1.0)
        if len(zero_edges):
            # Zero (declared lower bound) or a fixed measured electrical-coupling equivalent per edge.
            model.weight[zero_edges] = np.float32(replacement_weight)
        if len(eln_eln_edges):
            model.weight[eln_eln_edges] = np.float32(eln_eln_weight)
        if len(mod_edges):
            model.weight[mod_edges] = np.float32(0.0)
        if plan.get("orn_pn_uniform_mv") is not None:
            ga = np.load(graph); s_all = np.repeat(np.arange(len(ids)), np.diff(ga["ptr"]))
            opn = np.flatnonzero((classes == "olfactory")[s_all] & (classes == "ALPN")[ga["post"]])
            vv = np.float32(float(plan["orn_pn_uniform_mv"]))
            model.weight[opn] = np.where(model.weight[opn] > 0, vv, model.weight[opn])
        if plan.get("afferent_input_zero") is not None:
            graph_arrays = shared.arrays
            spec = plan["afferent_input_zero"]
            sel = np.isin(classes, list(spec.get('classes', [])))
            if spec.get('superclasses'):
                import pyarrow.feather as _feather
                _frame = _feather.read_table(ROOT / '.runtime/brain/data/annotations.feather').to_pandas().set_index('bodyId').reindex(ids)
                sel |= np.isin(_frame['superclass'].fillna('').astype(str).to_numpy(), list(spec['superclasses']))
            afferent_edges = np.flatnonzero(sel[graph_arrays["post"]])
            model.weight[afferent_edges] = np.float32(0.0)
        if len(pn_eln_edges):
            model.weight[pn_eln_edges] = np.float32(float(pn_eln_weight))
        for key, value in (audited or {}).items():
            model.weight[audited_sets[key]] = np.float32(float(value))
        if len(apl_edges):
            model.weight[apl_edges] = np.float32(0.0)
        if arm["scale"] != 1.0:
            # The single free parameter of the source model (0.275 mV per synapse), rescaled uniformly.
            model.weight *= np.float32(arm["scale"])
        damping = Damping(model, **damping_plan) if damping_plan is not None else None
        if damping is not None and gap_arrays is not None:
            damping.set_gap_junctions(*gap_arrays)
        if damping is not None and len(slow_edges):
            damping.set_slow_inhibition(slow_edges, float(slow_plan["fraction"]), float(slow_plan["tau_ms"]))
        if damping is not None and plan.get("adaptation_by_class") is not None:
            damping.set_adaptation_per_cell(adaptation_by_class(ROOT, ids, classes, plan["adaptation_by_class"]))
        if damping is not None and plan.get("inhibitory_floor_mv") is not None:
            damping.set_inhibitory_floor(float(plan["inhibitory_floor_mv"]))
        if damping is not None and plan.get("slow_conductance_per_unit") is not None:
            damping.set_slow_conductance(float(plan["slow_conductance_per_unit"]))
        if damping is not None and plan.get("slow_conductance_max") is not None:
            damping.set_slow_conductance_cap(float(plan["slow_conductance_max"]))
        if damping is not None and plan.get("graded_cells") is not None:
            gp = plan["graded_cells"]
            cells = np.flatnonzero(np.isin(types, gp["types"]))
            damping.set_graded_cells(cells, float(gp["rate_per_unit_per_ms"]))
        if damping is not None and plan.get("presynaptic_inhibition") is not None:
            ps = plan["presynaptic_inhibition"]
            graph_arrays = shared.arrays
            damping.set_presynaptic_inhibition(orn_outgoing_edges(ids, graph_arrays["ptr"], classes),
                                               np.flatnonzero(classes == "ALLN"), l_half_hz=float(ps["l_half_hz"]),
                                               f_min=float(ps.get("f_min", 0.25)), tau_rise_ms=float(ps.get("tau_rise_ms", 25.0)),
                                               tau_decay_ms=float(ps.get("tau_decay_ms", 1500.0)))
        rows = len(codes)
        counts = np.zeros((rows, len(selected)), dtype=np.int32)
        totals = np.zeros(rows, dtype=np.int64)
        window_totals = {k: np.zeros(n, dtype=np.int64) for k in win}
        hashes = []
        wall = 0.0
        for row, code in enumerate(codes):
            drive = series[row] if series is not None else currents[int(code)]
            if background_record is not None:
                drive = np.ascontiguousarray(drive + background, dtype=np.float32)
            if damping is None:
                observed, elapsed = step_with_current(model, drive, dt)
            else:
                observed, elapsed = damping.step_with_current(drive, dt)
            wall += elapsed
            counts[row] = observed[selected]
            totals[row] = observed.sum(dtype=np.int64)
            hashes.append(array_sha256(observed))
            for key, (lo, hi) in win.items():
                if lo <= row < hi:
                    window_totals[key] += observed
        path = output / f"{name}.npz"
        np.savez_compressed(path, input_codes=codes, selected_indices=selected, selected_counts=counts,
                            total_counts=totals, full_count_sha256=np.asarray(hashes), stimulated_cells=cells,
                            **{f"full_totals_{k}": v for k, v in window_totals.items()})
        summary = {"orn_type": arm["orn_type"], "weight_scale": float(arm["scale"]), "stimulated_cells": int(len(cells)),
                   "input_series": {k: v for k, v in series_record.items() if not hasattr(v, "shape")} if series is not None else None,
                   "file": str(path.relative_to(ROOT)), "sha256": file_sha256(path), "native_wall_seconds": wall,
                   "windows": {}}
        for key, (lo, hi) in win.items():
            c = counts[lo:hi]
            kc_counts = c[:, :len(kc)].sum(0)
            summary["windows"][key] = {
                "duration_ms": (hi - lo) * dt, "graph_spikes": int(totals[lo:hi].sum()),
                "graph_spikes_per_bin": float(totals[lo:hi].mean()),
                "active_neurons": int((window_totals[key] > 0).sum()),
                "stimulated_orn_spikes": int(window_totals[key][cells].sum()) if len(cells) else 0,
                "kc_responders": int((kc_counts > 0).sum()),
                "kc_responder_fraction": float((kc_counts > 0).mean()),
                "kc_spikes": int(kc_counts.sum()),
                "readout_spikes": {r: int(c[:, col].sum()) for r, col in readout_cols.items()}}
        late = window_totals["post_late"]
        active_late = np.flatnonzero(late)
        late_classes, per_class = np.unique(superclass[active_late], return_counts=True)
        summary["sustained"] = bool(late.sum() > 0)
        summary["post_late_active_by_superclass"] = {str(k): int(v) for k, v in zip(late_classes, per_class)}
        result["conditions"][name] = summary
        write_json(output / "run.json", result)
        stim = summary["windows"]["stimulus"]
        print(json.dumps({"condition": name, "orn_cells": summary["stimulated_cells"], "w": arm["scale"], "sustained": summary["sustained"],
                          "stim_active": stim["active_neurons"], "kc_frac": round(stim["kc_responder_fraction"], 4),
                          "readouts": stim["readout_spikes"], "wall": round(wall, 1)}), flush=True)
        del model, damping
        gc.collect()
    result["checks"] = {"sources_unchanged": all(file_sha256(ROOT / p) == c for p, c in provenance.items())}
    result.update(status="complete" if all(result["checks"].values()) else "technical_failure",
                  wall_seconds=time.perf_counter() - started)
    write_json(output / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "benchmarks/olfactory-route.json")
    args = parser.parse_args()
    output = ROOT / "outputs/olfactory-route" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid.uuid4().hex[:8])
    print(json.dumps({"output": str(output)}), flush=True)
    try:
        result = run(args.plan.resolve(), output)
    except Exception as error:
        if output.is_dir():
            write_json(output / "failure.json", {"error": repr(error)})
        raise
    print(json.dumps({"output": str(output), "status": result["status"]}), flush=True)
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
