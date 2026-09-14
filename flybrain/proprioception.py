"""Proprioceptive door: FlyGym leg state to leg-proprioceptor drive current.

The olfactory door (``flybrain.odor_world``) turns an arena odor field into a
per-neuron current on antennal ORNs.  This module is its walking-feedback twin:
it turns the MuJoCo body's per-leg joint state and ground load into a per-step,
C-contiguous float32 current vector over every graph neuron, in which annotated
leg proprioceptors receive current derived from measured body quantities.  This
is the feedback sense the gait research called essential -- the brain feeling
where its legs are and how loaded they are.

Design mirrors ``odor_world.ReceptorIndex`` / ``ORNTransduction``:

* ``ProprioceptorIndex`` builds population membership from annotation columns
  only (``class``, ``subclass``, ``entryNerve``, ``somaSide`` with ``rootSide``
  fallback).  No cell id is written by hand.  It is the proprioceptive analogue
  of ``ReceptorIndex``.
* ``ProprioceptiveTransduction`` holds the declared, cited drive relations and
  the isolated-cell rate-to-current inverse shared across FlyBrain probes.  It
  turns a body-state dict into the current vector, as ``sample_odor`` turns a
  pose plus odor field into a current vector.

Declared in docs/research/2026-09-14-proprioception-spec.md before any run.
Only the two organs whose leg-nerve coding has a measured body correlate are
mapped: chordotonal organ (femur-tibia angle and velocity, Mamiya et al. 2018)
and campaniform sensilla (leg load, Zill et al.).  Hair plates and every
non-leg-nerve organ stay unmapped, with counts reported.  This is an interface,
not a calibrated transduction model: the peak firing rate is a declared,
unmeasured parameter, and it is not installed in the live observer here.

``flybrain.body_afferents`` provides a combined proprioceptive+tactile map keyed
off a ``BodyAfferentSample`` dataclass and a MuJoCo reader; this module is the
dedicated proprioceptive door keyed off a plain body-state dict (the pattern the
olfactory and taste doors use), and reuses that reader through
``body_state_from_sample`` rather than duplicating the MuJoCo contact pass.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np


SCHEMA = "flybrain.proprioception.v1"
MODEL = "declared_leg_proprioceptor_interface_v1"

# Annotation class of the ~1,454 proprioceptive sensory cells.
PROPRIOCEPTIVE_CLASS = "mechanosensory_proprioceptive"

# Subclass strings, verbatim from annotations.feather.
CHORDOTONAL = "chordotonal organ"
CAMPANIFORM = "campaniform sensilla"
HAIR_PLATE = "hair plate"

# Leg nerve -> neuromere / leg segment (T1 front, T2 middle, T3 hind).
LEG_NERVES = {"ProLN": "T1", "MesoLN": "T2", "MetaLN": "T3"}
NEUROMERES = ("T1", "T2", "T3")
SIDES = ("L", "R")
# Body-state dict leg keys: side letter then neuromere, e.g. "LT1", "RT3".
LEG_KEYS = tuple(f"{side}{neuromere}" for neuromere in NEUROMERES for side in SIDES)

# Channels this door drives, and the organ subclass each reads.
CHANNELS = {"chordotonal": CHORDOTONAL, "campaniform": CAMPANIFORM}

# --- Femoral chordotonal organ coding (Mamiya, Gurung & Tuthill 2018, Neuron
# 100:636-650, doi 10.1016/j.neuron.2018.09.009, PMID 30293823). Subclass-
# specific driver lines: claw neurons (~20 cells) fire tonically with tibia
# position, silent near 90 deg and rising roughly linearly toward ~18 deg
# flexion or ~180 deg extension; club (~30) and hook (3) neurons fire phasically
# with movement (the swing spanning walking speeds was 360 deg/s). The
# annotations carry no claw/club/hook label, so the population drive is a
# count-weighted mixture of a position term and a movement term, not a per-cell
# assignment.
FECO_CLAW_CELLS = 20.0
FECO_CLUB_CELLS = 30.0
FECO_HOOK_CELLS = 3.0
_FECO_LABELED = FECO_CLAW_CELLS + FECO_CLUB_CELLS + FECO_HOOK_CELLS
POSITION_WEIGHT = FECO_CLAW_CELLS / _FECO_LABELED          # 20/53
MOVEMENT_WEIGHT = (FECO_CLUB_CELLS + FECO_HOOK_CELLS) / _FECO_LABELED  # 33/53
CLAW_NULL_ANGLE_DEG = 90.0
CLAW_HALF_RANGE_DEG = 90.0
MOVEMENT_REFERENCE_DEG_S = 360.0

# --- Campaniform sensilla coding (Zill, Dallmann, Buschges et al. 2018, J
# Neurophysiol 120:1807-1823, doi 10.1152/jn.00371.2018, PMID 30020837;
# Szczecinski, Dallmann, Quinn & Zill 2021, Bioinspir Biomim 16, doi
# 10.1088/1748-3190/ac1ced, PMID 34384067). CS discharge reflects the magnitude
# of the ground reaction force, graded to force amplitude. The 2021 model adds
# strong rate/adaptation (dF/dt) dynamics; those are declared unmapped here (a
# single per-step load is used, not its history), so the drive is the tonic
# force-magnitude term only, normalised by body weight.
LOAD_REFERENCE_FRACTION = 1.0  # one body weight on one leg saturates the drive.

# Isolated-cell current-to-rate relation shared across FlyBrain sensory doors:
# rate = 1000 / (2.2 + 20 ln(I / (I - 7))) Hz for I > 7, else 0.
RATE_REFRACTORY_MS = 2.2
RATE_TAU_MS = 20.0
RATE_THRESHOLD_CURRENT = 7.0

# Declared, not measured: the sources report calcium or afferent discharge, not
# a graph-cell peak rate. The rate at full drive is an explicit model parameter.
DEFAULT_PEAK_RATE_HZ = 100.0


def isolated_rate_hz(current: float) -> float:
    """Firing rate of one isolated model cell under constant current."""
    if current <= RATE_THRESHOLD_CURRENT:
        return 0.0
    return 1000.0 / (
        RATE_REFRACTORY_MS + RATE_TAU_MS * math.log(current / (current - RATE_THRESHOLD_CURRENT))
    )


def current_for_rate(rate_hz: np.ndarray | float) -> np.ndarray:
    """Invert ``isolated_rate_hz`` elementwise; a zero rate maps to zero current."""
    rate = np.asarray(rate_hz, dtype=np.float64)
    if not np.all(np.isfinite(rate)) or np.any(rate < 0):
        raise ValueError("rate_hz must be finite and nonnegative")
    limit = 1000.0 / RATE_REFRACTORY_MS
    if np.any(rate >= limit):
        raise ValueError(f"rate_hz must be below the refractory limit {limit:.3f} Hz")
    out = np.zeros(rate.shape, dtype=np.float64)
    active = rate > 0
    if np.any(active):
        exponent = (1000.0 / rate[active] - RATE_REFRACTORY_MS) / RATE_TAU_MS
        growth = np.exp(exponent)
        out[active] = RATE_THRESHOLD_CURRENT * growth / (growth - 1.0)
    return out


def _text_column(frame: Any, name: str, count: int) -> np.ndarray:
    """A DataFrame column as a string array; missing column or nulls become ''."""
    if name not in getattr(frame, "columns", []):
        return np.full(count, "", dtype=object)
    series = frame[name]
    return np.array(
        ["" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v) for v in series],
        dtype=object,
    )


class ProprioceptorIndex:
    """Graph indices of leg proprioceptors per organ, neuromere and side.

    Built by rule from the annotation columns ``class``, ``subclass``,
    ``entryNerve`` and side (``somaSide`` when present, else ``rootSide``);
    nothing is chosen by hand.  Only chordotonal-organ and campaniform-sensilla
    cells entering through a leg nerve (ProLN/MesoLN/MetaLN) become members;
    every other proprioceptor is counted as unmapped with a reason.
    """

    def __init__(self, classes: np.ndarray, subclasses: np.ndarray,
                 nerves: np.ndarray, sides: np.ndarray) -> None:
        classes = np.asarray(classes).astype(str)
        subclasses = np.asarray(subclasses).astype(str)
        nerves = np.asarray(nerves).astype(str)
        sides = np.asarray(sides).astype(str)
        shapes = {classes.shape, subclasses.shape, nerves.shape, sides.shape}
        if len(shapes) != 1 or classes.ndim != 1:
            raise ValueError("annotation columns must be aligned one-dimensional arrays")
        self.neuron_count = int(classes.size)

        proprioceptive = classes == PROPRIOCEPTIVE_CLASS
        self.proprioceptive_count = int(np.count_nonzero(proprioceptive))
        organ_of = {sub: channel for channel, sub in CHANNELS.items()}

        members: dict[str, list[int]] = {}
        self.population_channel: dict[str, str] = {}
        unmapped: dict[str, int] = {}
        for index in np.flatnonzero(proprioceptive):
            sub, nerve, side = subclasses[index], nerves[index], sides[index]
            channel = organ_of.get(sub)
            neuromere = LEG_NERVES.get(nerve)
            side_letter = side if side in SIDES else None
            if channel is None or neuromere is None or side_letter is None:
                unmapped[self._reason(sub, nerve, neuromere, side_letter)] = (
                    unmapped.get(self._reason(sub, nerve, neuromere, side_letter), 0) + 1
                )
                continue
            name = f"{channel}:{neuromere}:{side_letter}"
            members.setdefault(name, []).append(int(index))
            self.population_channel[name] = channel

        self.populations: dict[str, np.ndarray] = {
            name: np.asarray(sorted(idx), dtype=np.int64) for name, idx in sorted(members.items())
        }
        self.unmapped = dict(sorted(unmapped.items()))
        self.mapped_count = int(sum(len(v) for v in self.populations.values()))

    @staticmethod
    def _reason(sub: str, nerve: str, neuromere: str | None, side_letter: str | None) -> str:
        label = f"{sub or 'none'} via {nerve or 'no nerve'}"
        if neuromere is None:
            return f"{label}: not a leg nerve (no T1/T2/T3 mapping)"
        if side_letter is None:
            return f"{label}: no L/R side"
        if sub == HAIR_PLATE:
            return f"{label}: hair plate has no joint-excursion reference in the body model"
        return f"{label}: organ has no measured body correlate"

    @classmethod
    def from_annotations(cls, root: str | Path) -> "ProprioceptorIndex":
        """Load the retained graph ids and annotation columns (needs pyarrow)."""
        import pyarrow.feather as feather

        base = Path(root)
        with np.load(base / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz") as graph:
            ids = np.asarray(graph["ids"])
        frame = feather.read_table(base / ".runtime/brain/data/annotations.feather").to_pandas()
        frame = frame.set_index("bodyId").reindex(ids).reset_index()
        n = int(ids.size)
        classes = _text_column(frame, "class", n)
        subclasses = _text_column(frame, "subclass", n)
        nerves = _text_column(frame, "entryNerve", n)
        soma = _text_column(frame, "somaSide", n)
        root_side = _text_column(frame, "rootSide", n)
        sides = np.where(soma != "", soma, root_side)
        return cls(classes, subclasses, nerves, sides)

    def indices(self, channel: str, neuromere: str, side: str) -> np.ndarray:
        return self.populations.get(f"{channel}:{neuromere}:{side}", np.empty(0, dtype=np.int64))

    def counts(self) -> dict[str, int]:
        return {name: int(len(idx)) for name, idx in self.populations.items()}


def _finite_leg_value(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True)
class ProprioceptiveTransduction:
    """Declared drive relations and the rate-to-current inverse.

    Each channel drive is dimensionless in [0, 1], derived from the cited
    physiology, not fitted to any outcome.  ``current`` maps a body-state dict
    to a per-neuron current vector over the graph.
    """

    index: ProprioceptorIndex
    peak_rate_hz: float = DEFAULT_PEAK_RATE_HZ

    def __post_init__(self) -> None:
        if not isinstance(self.index, ProprioceptorIndex):
            raise ValueError("index must be a ProprioceptorIndex")
        if not math.isfinite(self.peak_rate_hz) or self.peak_rate_hz <= 0:
            raise ValueError("peak_rate_hz must be positive and finite")

    @staticmethod
    def chordotonal_drive(angle_deg: float, velocity_deg_s: float) -> float:
        """FeCO population drive: count-weighted position + movement (Mamiya 2018)."""
        position = min(abs(angle_deg - CLAW_NULL_ANGLE_DEG) / CLAW_HALF_RANGE_DEG, 1.0)
        movement = min(abs(velocity_deg_s) / MOVEMENT_REFERENCE_DEG_S, 1.0)
        return POSITION_WEIGHT * position + MOVEMENT_WEIGHT * movement

    @staticmethod
    def campaniform_drive(load_fraction: float) -> float:
        """CS drive graded to ground reaction force magnitude (Zill 2018)."""
        return min(max(load_fraction / LOAD_REFERENCE_FRACTION, 0.0), 1.0)

    def leg_drive(self, channel: str, leg: Mapping[str, Any]) -> float:
        if channel == "chordotonal":
            angle = _finite_leg_value(leg.get("femur_tibia_angle_deg"), "femur_tibia_angle_deg")
            velocity = _finite_leg_value(leg.get("femur_tibia_velocity_deg_s"), "femur_tibia_velocity_deg_s")
            return self.chordotonal_drive(angle, velocity)
        if channel == "campaniform":
            load = _finite_leg_value(leg.get("load_fraction"), "load_fraction")
            if load < 0:
                raise ValueError("load_fraction must be nonnegative")
            return self.campaniform_drive(load)
        raise KeyError(f"unknown channel {channel!r}")

    def current(self, body_state: Mapping[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
        """Per-neuron current vector from one body-state dict, plus a record.

        ``body_state`` maps each leg key in ``LEG_KEYS`` (side letter then
        neuromere, e.g. ``"LT1"``) to a mapping carrying ``femur_tibia_angle_deg``,
        ``femur_tibia_velocity_deg_s`` and ``load_fraction``.  Every cell in a
        population receives the same current; rate = peak_rate_hz * drive.
        """
        legs = body_state.get("legs", body_state) if isinstance(body_state, Mapping) else None
        if not isinstance(legs, Mapping):
            raise ValueError("body_state must be a mapping of leg keys to per-leg quantities")
        missing = [key for key in LEG_KEYS if key not in legs]
        if missing:
            raise ValueError(f"body_state is missing legs: {missing}")

        current = np.zeros(self.index.neuron_count, dtype=np.float32)
        driven: dict[str, dict[str, Any]] = {}
        for name, members in self.index.populations.items():
            channel, neuromere, side = name.split(":")
            leg_key = f"{side}{neuromere}"
            drive = self.leg_drive(channel, legs[leg_key])
            rate = self.peak_rate_hz * drive
            value = float(current_for_rate(rate))
            if value > 0.0:
                current[members] = np.float32(value)
            driven[name] = {"cells": int(len(members)), "drive": drive,
                            "rate_hz": rate, "current": value}
        contiguous = np.ascontiguousarray(current, dtype=np.float32)
        assert contiguous.flags.c_contiguous and contiguous.shape == (self.index.neuron_count,)
        record = {
            "schema": SCHEMA, "model": MODEL, "peak_rate_hz": self.peak_rate_hz,
            "peak_current": float(current_for_rate(self.peak_rate_hz)),
            "driven_cells": int(np.count_nonzero(contiguous)),
            "populations": driven,
            "transduction": {
                "chordotonal": "drive = (20/53) clip(|angle-90|/90) + (33/53) clip(|velocity|/360); "
                               "rate = peak * drive; I = 7 e^x/(e^x-1), x = (1000/rate - 2.2)/20",
                "campaniform": "drive = clip(load_fraction); rate = peak * drive; same current inverse",
            },
        }
        return contiguous, record

    @staticmethod
    def body_state_from_sample(sample: Any) -> dict[str, Any]:
        """Build a body-state dict from a ``flybrain.body_afferents.BodyAfferentSample``.

        Reuses the existing FlyGym/MuJoCo reader (femur-tibia angle from body
        frames, hinge qvel, contact-force load) instead of duplicating it.  The
        sample orders legs as ``lf, lm, lh, rf, rm, rh``; those map to leg keys
        ``LT1, LT2, LT3, RT1, RT2, RT3``.
        """
        sample.validate()
        sample_order = ("LT1", "LT2", "LT3", "RT1", "RT2", "RT3")
        angle = np.asarray(sample.femur_tibia_angle_deg, dtype=np.float64)
        velocity = np.asarray(sample.femur_tibia_velocity_deg_s, dtype=np.float64)
        load = np.asarray(sample.leg_load_fraction, dtype=np.float64)
        legs = {
            key: {
                "femur_tibia_angle_deg": float(angle[i]),
                "femur_tibia_velocity_deg_s": float(velocity[i]),
                "load_fraction": float(load[i]),
            }
            for i, key in enumerate(sample_order)
        }
        return {"legs": legs}

    def summary(self) -> dict[str, Any]:
        by_channel: dict[str, dict[str, int]] = {}
        for name, members in self.index.populations.items():
            channel, neuromere, _side = name.split(":")
            bucket = by_channel.setdefault(channel, {"total": 0, "T1": 0, "T2": 0, "T3": 0})
            bucket["total"] += int(len(members))
            bucket[neuromere] += int(len(members))
        return {
            "schema": SCHEMA, "model": MODEL,
            "neuron_count": self.index.neuron_count,
            "proprioceptive_count": self.index.proprioceptive_count,
            "mapped_count": self.index.mapped_count,
            "unmapped_count": self.index.proprioceptive_count - self.index.mapped_count,
            "peak_rate_hz": self.peak_rate_hz,
            "peak_current": float(current_for_rate(self.peak_rate_hz)),
            "rate_relation": "rate_hz = 1000 / (2.2 + 20 ln(I / (I - 7))) for I > 7, else 0",
            "channels": by_channel,
            "populations": self.index.counts(),
            "unmapped": self.index.unmapped,
            "citations": {
                "chordotonal": "Mamiya, Gurung & Tuthill 2018, Neuron 100:636-650, "
                               "doi:10.1016/j.neuron.2018.09.009 (PMID 30293823)",
                "campaniform": "Zill, Dallmann, Buschges et al. 2018, J Neurophysiol 120:1807-1823, "
                               "doi:10.1152/jn.00371.2018 (PMID 30020837); Szczecinski, Dallmann, "
                               "Quinn & Zill 2021, Bioinspir Biomim 16, doi:10.1088/1748-3190/ac1ced "
                               "(PMID 34384067)",
            },
            "not_modeled": [
                "hair plate joint-position-at-extremes coding (no joint-excursion reference in the body model)",
                "claw/club/hook subtype separation (no subtype label in annotations)",
                "campaniform rate/adaptation dynamics dF/dt and hysteresis (single per-step load used)",
                "club vibration frequency (no vibration source in the simulator)",
                "haltere, wing, notum, abdomen, neck proprioceptors (no matching body joint or force)",
            ],
        }


def _validation(root: str | Path) -> None:
    """Build the map over the real graph and print coverage."""
    import json

    index = ProprioceptorIndex.from_annotations(root)
    door = ProprioceptiveTransduction(index)
    summary = door.summary()
    print(f"graph neurons: {summary['neuron_count']}")
    print(f"proprioceptive cells: {summary['proprioceptive_count']}")
    print(f"mapped (leg chordotonal + campaniform): {summary['mapped_count']}")
    print(f"unmapped proprioceptive: {summary['unmapped_count']}")
    print("per channel x neuromere:")
    for channel, bucket in summary["channels"].items():
        print(f"  {channel:12s} total={bucket['total']:3d}  "
              f"T1={bucket['T1']:3d} T2={bucket['T2']:3d} T3={bucket['T3']:3d}")
    print("per population (organ:neuromere:side):")
    for name, count in summary["populations"].items():
        print(f"  {name:22s} {count}")
    print("unmapped reasons:")
    for reason, count in summary["unmapped"].items():
        print(f"  {count:4d}  {reason}")

    # One synthetic body step: T1 legs mid-swing, T3 legs loaded in stance.
    legs = {key: {"femur_tibia_angle_deg": 90.0, "femur_tibia_velocity_deg_s": 0.0,
                  "load_fraction": 0.0} for key in LEG_KEYS}
    legs["LT1"].update(femur_tibia_angle_deg=40.0, femur_tibia_velocity_deg_s=300.0)
    legs["RT1"].update(femur_tibia_angle_deg=40.0, femur_tibia_velocity_deg_s=300.0)
    legs["LT3"].update(load_fraction=0.5)
    legs["RT3"].update(load_fraction=0.5)
    current, record = door.current({"legs": legs})
    print(f"\nsynthetic step: {record['driven_cells']} cells driven, "
          f"max current {float(current.max()):.3f}")
    print(json.dumps({"peak_current": summary["peak_current"],
                      "channels": summary["channels"]}, indent=2))


if __name__ == "__main__":
    import sys

    _validation(sys.argv[1] if len(sys.argv) > 1 else ".")
