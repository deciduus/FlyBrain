"""Thermo/hygrosensory door: arena temperature and humidity to antennal drive.

Declared in docs/research/2026-09-14-thermo-hygro-spec.md before this module
ran. It is the thermosensory and hygrosensory counterpart of the olfactory door
(flybrain/odor_world.py): world geometry and body pose in, a per-neuron current
vector out, nothing else. No learning rule, decoder, reward, action or cue label
takes part.

An arena source is a warm/cool spot (temperature) or a moist/dry spot
(humidity). Its field is the steady point-source Laplace solution, exactly the
plume form of odor_world, so the same arena machinery works; here the amplitude
is signed (a cool spot lowers the local temperature, a dry spot lowers the local
humidity). The fly's antenna position gives the local value. Deviation from the
declared preferred value is converted to a firing rate by the same saturating
rule and to a current by the same Shiu et al. 2024 inverse used for odor, so the
two doors are dimensionally identical downstream.

Cell grouping is by the connectome's own annotations: class == "thermosensory"
(types TRN_VP*) and class == "hygrosensory" (types HRN_VP*). Within each class
the hot/cold and moist/dry split is by type, using the measured VP-glomerulus
valences of Marin et al. 2020 (doi:10.1016/j.cub.2020.06.028). Types whose
valence is unconfirmed are carried as declared stand-ins and receive no
directional drive; every such choice is recorded in the output.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

# Reuse the olfactory door's validated transduction so both modalities share
# one rate->current relation (Shiu et al. 2024, doi:10.1038/s41586-024-07763-9)
# and one bilateral antenna reader.
from flybrain.odor_world import (
    RATE_MAX_HZ,
    _finite,
    _point,
    antenna_positions,
    antenna_positions_from_simulation,  # re-exported for callers with a live body
    current_for_rate,
    rate_for_concentration,
)

MODEL = "steady_point_source_field_v1"
SCHEMA = "flybrain.thermo_hygro.v1"
THERMO_CLASS = "thermosensory"
HYGRO_CLASS = "hygrosensory"
TRN_PREFIX = "TRN_"
HRN_PREFIX = "HRN_"
ANTENNAL_NERVE = "AN"
SIDES = ("L", "R")
UNKNOWN_SIDE_RULE = "value at the mean of the two antennal fields; declared"
MODALITIES = ("temperature", "humidity")

# Fly comfort set point. ~25 C preferred temperature and an intermediate
# humidity preference are the classical behavioural results (Sayeed and Benzer
# 1996, doi:10.1073/pnas.93.12.6079); the exact set points are declared per run.
DEFAULT_PREFERRED = {"temperature": 25.0, "humidity": 70.0}
DEFAULT_AMBIENT = {"temperature": 25.0, "humidity": 70.0}

# Measured valence per VP glomerulus (Marin et al. 2020,
# doi:10.1016/j.cub.2020.06.028, Figure 1P and Results): aristal heating-
# responsive Gr28b.d neurons -> VP2; aristal cooling-responsive Ir21a neurons
# -> VP3; saccular Ir40a dry-air neurons -> VP4; saccular Ir68a humid-air
# neurons -> VP5. VP1d/VP1l/VP1m are the three sub-glomeruli Marin split out of
# the old "VP1"; their valences are proposed from receptor markers and are
# explicitly "awaiting confirmation", so they are declared stand-ins here.
# Poles: "hot"/"cold" for thermosensory, "moist"/"dry" for hygrosensory,
# "ambiguous" for a type whose directional valence is unconfirmed (no drive).
THERMO_VALENCE: dict[str, dict[str, Any]] = {
    "TRN_VP2": {"pole": "hot", "receptor": "Gr28b.d",
                "evidence": "heating-responsive aristal neurons -> VP2 (Gallio 2011 doi:10.1016/j.cell.2011.01.028; Marin 2020 doi:10.1016/j.cub.2020.06.028)"},
    "TRN_VP3a": {"pole": "cold", "receptor": "Ir21a",
                 "evidence": "cooling-responsive aristal neurons -> VP3 (Gallio 2011; Frank 2015 doi:10.1038/nature14284; Marin 2020)"},
    "TRN_VP3b": {"pole": "cold", "receptor": "Ir21a",
                 "evidence": "cooling-responsive aristal neurons -> VP3 (Gallio 2011; Frank 2015; Marin 2020)"},
    "TRN_VP1m": {"pole": "ambiguous", "receptor": "Ir68a",
                 "evidence": "connectome classes VP1m thermosensory, but Marin 2020 finds Ir68a expression and proposes putative humidity; valence unconfirmed -> stand-in, no directional drive"},
}
HYGRO_VALENCE: dict[str, dict[str, Any]] = {
    "HRN_VP4": {"pole": "dry", "receptor": "Ir40a",
                "evidence": "Ir40a dry-air-responsive saccular neurons -> VP4 (Enjin 2016 doi:10.1016/j.cub.2016.03.049; Knecht 2016 doi:10.7554/eLife.17879; Marin 2020)"},
    "HRN_VP5": {"pole": "moist", "receptor": "Ir68a",
                "evidence": "Ir68a humid-air-responsive saccular neurons -> VP5 (Marin 2020, Figure 1P)"},
    "HRN_VP1d": {"pole": "dry", "receptor": "Ir40a",
                 "evidence": "Ir40a-positive, groups with the dry VP4 line; Marin 2020 designates it the old VP1 and reports weak/ambiguous cooling/dry/ammonia responses (evaporative cooling) -> assigned dry as a declared stand-in"},
    "HRN_VP1l": {"pole": "ambiguous", "receptor": "Ir21a",
                 "evidence": "connectome classes VP1l hygrosensory, but Marin 2020 finds Ir21a expression and proposes putative cooling; valence unconfirmed -> stand-in, no directional drive"},
}
VALENCE = {THERMO_CLASS: THERMO_VALENCE, HYGRO_CLASS: HYGRO_VALENCE}
POLE_BY_MODALITY = {"temperature": ("hot", "cold"), "humidity": ("moist", "dry")}
CLASS_BY_MODALITY = {"temperature": THERMO_CLASS, "humidity": HYGRO_CLASS}


@dataclass(frozen=True)
class ThermoHygroSource:
    """A warm/cool spot (temperature) or moist/dry spot (humidity) in the arena.

    The field around it is the steady Laplace point-source solution,
    ``value(r) = ambient + amplitude / (4 pi D max(r, r0))`` (the plume form of
    odor_world; steady heat conduction and steady vapour diffusion obey the same
    equation). ``amplitude`` is signed: positive raises the local value (a warm
    or moist spot), negative lowers it (a cool or dry spot). The ambient
    far-field value is supplied by the sampler, not the source, so several
    sources of one modality superpose by adding their offsets to one ambient.
    """

    id: str
    modality: str
    center_xyz_mm: tuple[float, float, float]
    amplitude: float = 10.0
    diffusivity_mm2_s: float = 5.0
    source_radius_mm: float = 0.75
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip() or len(self.id) > 128:
            raise ValueError("id must be a non-empty string of at most 128 characters")
        if self.modality not in MODALITIES:
            raise ValueError(f"modality must be one of {MODALITIES}")
        object.__setattr__(self, "center_xyz_mm", _point(self.center_xyz_mm, "center_xyz_mm"))
        object.__setattr__(self, "amplitude", _finite(self.amplitude, "amplitude"))
        object.__setattr__(self, "diffusivity_mm2_s", _finite(self.diffusivity_mm2_s, "diffusivity_mm2_s"))
        object.__setattr__(self, "source_radius_mm", _finite(self.source_radius_mm, "source_radius_mm"))
        if self.diffusivity_mm2_s <= 0 or self.source_radius_mm <= 0:
            raise ValueError("diffusivity_mm2_s and source_radius_mm must be positive")
        if not isinstance(self.enabled, (bool, np.bool_)):
            raise ValueError("enabled must be boolean")
        object.__setattr__(self, "enabled", bool(self.enabled))

    def offset(self, points: np.ndarray) -> np.ndarray:
        """Signed field offset A / (4 pi D r), clamped inside the source radius."""

        xyz = np.asarray(points, dtype=np.float64)
        if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
            raise ValueError("sample points must be finite XYZ rows")
        if not self.enabled:
            return np.zeros(len(xyz), dtype=np.float64)
        distance = np.linalg.norm(xyz - np.asarray(self.center_xyz_mm), axis=1)
        radius = np.maximum(distance, self.source_radius_mm)
        return self.amplitude / (4.0 * math.pi * self.diffusivity_mm2_s * radius)

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.id, "modality": self.modality, "center_xyz_mm": list(self.center_xyz_mm),
            "amplitude": self.amplitude, "diffusivity_mm2_s": self.diffusivity_mm2_s,
            "source_radius_mm": self.source_radius_mm, "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "ThermoHygroSource":
        if not isinstance(value, Mapping):
            raise ValueError("source must be a mapping")
        allowed = {"id", "modality", "center_xyz_mm", "amplitude", "diffusivity_mm2_s", "source_radius_mm", "enabled", "note"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"source has unknown fields: {sorted(unknown)}")
        fields = {key: value[key] for key in value if key != "note"}
        if "id" not in fields or "modality" not in fields or "center_xyz_mm" not in fields:
            raise ValueError("source needs id, modality and center_xyz_mm")
        return cls(**fields)


class ThermoHygroIndex:
    """Graph indices of antennal thermo/hygrosensory cells, split by valence pole.

    Built by rule from the annotation columns ``class``, ``type`` and
    ``rootSide``; nothing is chosen by hand. A cell joins a pole only if its
    class is thermosensory/hygrosensory, its entry nerve is the antennal nerve,
    and its type appears in the declared valence table above. Types with an
    "ambiguous" pole are counted but never driven with a sign.
    """

    def __init__(self, classes: np.ndarray, types: np.ndarray,
                 root_sides: np.ndarray, entry_nerves: np.ndarray) -> None:
        classes = np.asarray(classes).astype(str)
        types = np.asarray(types).astype(str)
        sides = np.asarray(root_sides).astype(str)
        nerves = np.asarray(entry_nerves).astype(str)
        shapes = {classes.shape, types.shape, sides.shape, nerves.shape}
        if classes.ndim != 1 or len(shapes) != 1:
            raise ValueError("annotation columns must be aligned one-dimensional arrays")
        self.neuron_count = int(len(classes))
        self.thermo_count = int(np.count_nonzero(classes == THERMO_CLASS))
        self.hygro_count = int(np.count_nonzero(classes == HYGRO_CLASS))

        # Per-type index groups (L/R/unknown), with the declared pole and the
        # count of any class-member cells excluded because they enter on a
        # non-antennal nerve or carry an unmapped type.
        self._by_type: dict[str, dict[str, Any]] = {}
        self.types: dict[str, list[str]] = {THERMO_CLASS: [], HYGRO_CLASS: []}
        self.non_antennal_excluded = 0
        self.unmapped_types: dict[str, int] = {}
        for cls_name, table in VALENCE.items():
            member = classes == cls_name
            antennal = member & (nerves == ANTENNAL_NERVE)
            self.non_antennal_excluded += int(np.count_nonzero(member & ~antennal))
            for name in sorted(set(types[antennal].tolist())):
                pole = table.get(name, {}).get("pole")
                if pole is None:
                    self.unmapped_types[name] = int(np.count_nonzero(antennal & (types == name)))
                    continue
                self.types[cls_name].append(name)
                sel = antennal & (types == name)
                self._by_type[name] = {
                    "class": cls_name, "pole": pole,
                    "L": np.flatnonzero(sel & (sides == "L")).astype(np.int64),
                    "R": np.flatnonzero(sel & (sides == "R")).astype(np.int64),
                    "unknown": np.flatnonzero(sel & ~np.isin(sides, SIDES)).astype(np.int64),
                }

    @classmethod
    def from_annotations(cls, root: str | Path) -> "ThermoHygroIndex":
        """Load the retained graph ids and annotation columns (needs pyarrow)."""

        import pyarrow.feather as feather

        base = Path(root)
        with np.load(base / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz") as graph:
            ids = np.asarray(graph["ids"])
        frame = feather.read_table(base / ".runtime/brain/data/annotations.feather").to_pandas()
        frame = frame.set_index("bodyId").reindex(ids)
        return cls(
            frame["class"].fillna("").astype(str).to_numpy(),
            frame["type"].fillna("").astype(str).to_numpy(),
            frame["rootSide"].fillna("unknown").astype(str).to_numpy(),
            frame["entryNerve"].fillna("").astype(str).to_numpy(),
        )

    def indices(self, cell_type: str, side: str) -> np.ndarray:
        if cell_type not in self._by_type:
            raise KeyError(f"{cell_type} is not a mapped thermo/hygro type of this graph")
        if side not in ("L", "R", "unknown"):
            raise KeyError("side must be L, R or unknown")
        return self._by_type[cell_type][side]

    def counts(self, cell_type: str) -> dict[str, int]:
        return {side: int(len(self.indices(cell_type, side))) for side in ("L", "R", "unknown")}

    def pole(self, cell_type: str) -> str:
        return self._by_type[cell_type]["pole"]

    def types_for_pole(self, pole: str) -> list[str]:
        return sorted(name for name, entry in self._by_type.items() if entry["pole"] == pole)

    def coverage(self) -> dict[str, Any]:
        """Cell counts by class and by valence pole; the validation summary."""

        report: dict[str, Any] = {
            "neuron_count": self.neuron_count,
            "thermosensory_class_cells": self.thermo_count,
            "hygrosensory_class_cells": self.hygro_count,
            "non_antennal_excluded": self.non_antennal_excluded,
            "unmapped_types": self.unmapped_types,
            "poles": {}, "types": {},
        }
        for pole in ("hot", "cold", "moist", "dry", "ambiguous"):
            names = self.types_for_pole(pole)
            total = sum(sum(self.counts(name).values()) for name in names)
            report["poles"][pole] = {"cells": int(total), "types": names}
        for name, entry in sorted(self._by_type.items()):
            report["types"][name] = {"class": entry["class"], "pole": entry["pole"],
                                     "counts": self.counts(name), "cells": sum(self.counts(name).values())}
        return report


def _deviation_signal(pole: str, value: float, preferred: float) -> float:
    """Rectified drive for one pole: how far the local value is on the aversive side.

    hot fires when it is warmer than preferred, cold when cooler; moist when more
    humid than preferred, dry when drier. Exactly (value - preferred) or
    (preferred - value), clamped at zero (the declared rule of the spec).
    """

    if pole in ("hot", "moist"):
        return max(value - preferred, 0.0)
    if pole in ("cold", "dry"):
        return max(preferred - value, 0.0)
    return 0.0  # ambiguous: carried, never driven


def sample_thermo_hygro(
    sources: Sequence[ThermoHygroSource],
    pose: Any,
    index: ThermoHygroIndex,
    *,
    preferred: Mapping[str, float] = DEFAULT_PREFERRED,
    ambient: Mapping[str, float] = DEFAULT_AMBIENT,
    half_max: Mapping[str, float],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Current on every graph neuron from the arena temperature/humidity fields.

    ``half_max`` gives the half-maximal deviation (in C for temperature, in the
    humidity unit for humidity) at which a pole reaches half of RATE_MAX; it is
    the declared gain of this door. Fields are evaluated at the two antenna
    positions read from the body pose. Every number is computed and validated
    before the output vector is assembled.
    """

    if not isinstance(sources, Sequence) or isinstance(sources, (str, bytes)):
        raise ValueError("sources must be a sequence of ThermoHygroSource")
    if any(not isinstance(source, ThermoHygroSource) for source in sources):
        raise ValueError("sources must be a sequence of ThermoHygroSource")
    if len({source.id for source in sources}) != len(sources):
        raise ValueError("source ids must be unique")
    if not isinstance(index, ThermoHygroIndex):
        raise ValueError("index must be a ThermoHygroIndex")
    for name, mapping in (("preferred", preferred), ("ambient", ambient), ("half_max", half_max)):
        if not isinstance(mapping, Mapping):
            raise ValueError(f"{name} must map each modality to a value")
    pref = {m: _finite(preferred[m], f"preferred[{m}]") for m in MODALITIES}
    amb = {m: _finite(ambient[m], f"ambient[{m}]") for m in MODALITIES}
    k = {m: _finite(half_max[m], f"half_max[{m}]", low=0.0) for m in MODALITIES}
    if any(k[m] <= 0 for m in MODALITIES):
        raise ValueError("half_max values must be positive")

    left, right = antenna_positions(pose)
    points = np.vstack((left, right))

    # Local value of each modality at the two antennae: ambient plus every
    # source offset of that modality (superposition of the linear Laplace field).
    field = {m: np.full(2, amb[m], dtype=np.float64) for m in MODALITIES}
    source_records = []
    for source in sources:
        off = source.offset(points)
        field[source.modality] = field[source.modality] + off
        source_records.append({
            **source.to_record(),
            "distance_left_mm": float(np.linalg.norm(left - source.center_xyz_mm)),
            "distance_right_mm": float(np.linalg.norm(right - source.center_xyz_mm)),
            "offset_left": float(off[0]), "offset_right": float(off[1]),
        })

    groups: dict[str, Any] = {}
    drive: list[tuple[np.ndarray, float]] = []
    for cell_type in sorted(index._by_type):
        entry = index._by_type[cell_type]
        pole = entry["pole"]
        modality = "temperature" if entry["class"] == THERMO_CLASS else "humidity"
        values = {
            "L": float(field[modality][0]),
            "R": float(field[modality][1]),
            "unknown": float(0.5 * (field[modality][0] + field[modality][1])),
        }
        signals = {side: _deviation_signal(pole, value, pref[modality]) for side, value in values.items()}
        rates = {side: rate_for_concentration(sig, k[modality]) for side, sig in signals.items()}
        currents = {side: current_for_rate(rate) for side, rate in rates.items()}
        for side in ("L", "R", "unknown"):
            drive.append((index.indices(cell_type, side), currents[side]))
        groups[cell_type] = {
            "class": entry["class"], "modality": modality, "pole": pole,
            "receptor": VALENCE[entry["class"]][cell_type].get("receptor"),
            "local_value": values, "deviation_signal": signals,
            "rate_hz": rates, "current": currents, "cell_counts": index.counts(cell_type),
            "driven": pole != "ambiguous",
        }

    current = np.zeros(index.neuron_count, dtype=np.float32)
    for indices, value in drive:
        current[indices] = np.float32(value)
    current = np.ascontiguousarray(current, dtype=np.float32)
    record = {
        "schema": SCHEMA, "model": MODEL,
        "antennae": {"left_xyz_mm": left.tolist(), "right_xyz_mm": right.tolist(),
                     "mount": pose.get("antennae", {}).get("mount") if isinstance(pose, Mapping) else None},
        "preferred": pref, "ambient": amb, "half_max": k,
        "sources": source_records, "groups": groups,
        "driven_cells": int(np.count_nonzero(current)),
        "non_antennal_excluded": index.non_antennal_excluded,
        "unmapped_types": index.unmapped_types,
        "unknown_side_rule": UNKNOWN_SIDE_RULE,
        "transduction": "signal = rectified deviation from preferred; rate = 200 s/(s+K) Hz; I = 7 e^x/(e^x-1), x = (1000/rate - 2.2)/20; linear below 10 Hz (reused from odor_world)",
        "field": "steady point-source Laplace field, value = ambient + A/(4 pi D max(r, r0)); A signed; no wind, turbulence, boundary or time dependence",
    }
    return current, record


def load_plan(path: str | Path) -> dict[str, Any]:
    """Read declared sources, set points and half-max constants from a plan file."""

    import json

    with Path(path).open("r", encoding="utf-8") as handle:
        plan = json.load(handle)
    if not isinstance(plan, dict) or plan.get("schema") != "flybrain.thermo_hygro.plan.v1":
        raise ValueError("unsupported thermo/hygro plan schema")
    sources = [ThermoHygroSource.from_dict(entry) for entry in plan.get("sources", [])]
    result: dict[str, Any] = {"sources": sources}
    for key in ("preferred", "ambient"):
        block = plan.get(key)
        if block is not None:
            result[key] = {m: _finite(block[m], f"{key}[{m}]") for m in MODALITIES}
    half_max = plan.get("transduction", {}).get("half_max_deviation")
    if not isinstance(half_max, dict):
        raise ValueError("plan must declare transduction.half_max_deviation")
    result["half_max"] = {m: _finite(half_max[m], f"half_max[{m}]", low=0.0) for m in MODALITIES}
    return result
