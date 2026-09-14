"""Antennal mechanosensory door: air-particle motion and gravity to Johnston's-organ current.

Declared in docs/research/2026-09-14-hearing-spec.md before this module ran. It
is the auditory/vestibular counterpart of the olfactory door
(flybrain/odor_world.py): an external stimulus in, a per-neuron current vector
over the retained 166,700-neuron MaleCNS graph out, nothing else. No learning
rule, decoder, reward, action, cue label or brain simulation takes part.

FlyGym does not simulate air acoustics, so the stimulus is declared as an
EXTERNAL scalar/vector the arena provides: a wind vector (world frame), a sound
amplitude and frequency, and the body orientation quaternion (from qpos). The
body signal that IS available (gravity direction) is derived from the quaternion.

Measured grounding (both DOIs verified through PubMed before this was written):
  * Johnston's organ houses distinct mechanosensory clusters: sound-sensitive
    neurons (phasic, small bidirectional displacements; express NompC) and
    gravity/wind-sensitive neurons (tonic, unidirectional static deflection of
    larger magnitude), with different response properties and central
    projections (Kamikouchi et al. 2009, Nature 458:165-171,
    doi:10.1038/nature07810; Yorozu et al. 2009, Nature 458:201-205,
    doi:10.1038/nature07843).
  * The retained connectome annotates these very clusters: JO cells carry
    subclass 'auditory' (JO-A/B, near-field sound/courtship song) and
    'wind_gravity' (JO-C/D/E, static deflection = gravity and wind). That
    functional split is used directly; it is a measured annotation, not a guess.

Stand-ins (declared, uncalibrated): the antennal deflection geometry, the
frequency-tuning curve shape, and the deflection->rate half-saturation
constants have no fly-arena measurement here and are marked as such below.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

# The isolated-cell current<->rate relation is shared with the olfactory door
# (Shiu et al. 2024, doi:10.1038/s41586-024-07763-9): the same retained model
# cell, so the same inverse. Reused rather than re-declared.
from flybrain.odor_world import (
    RATE_FLOOR_HZ,
    RATE_MAX_HZ,
    current_for_rate,
    rate_for_concentration,
    _finite,
)

SCHEMA = "flybrain.antennal_mechanosensation.v1"
MODEL = "johnstons_organ_subclass_door_v1"

# --- Cell selection rule (all measured annotation columns) -----------------
MECHANO_CLASS = "mechanosensory"
JO_TYPE_PREFIX = "JO"          # Johnston's organ neuron types are named JO-*
ANTENNAL_NERVE = "AN"          # JO neurons enter the brain through the antennal nerve
SIDES = ("L", "R")

# --- Functional channels, keyed by the connectome subclass -----------------
# The subclass string is the measured functional identity (Kamikouchi 2009,
# Yorozu 2009). 'grooming' JO cells (JO-F) are antennal-grooming command-like
# cells, not air/gravity transducers, so they are mapped to a named group but
# receive no external-stimulus drive.
SOUND_SUBCLASS = "auditory"
WIND_GRAVITY_SUBCLASS = "wind_gravity"
GROOMING_SUBCLASS = "grooming"
DRIVEN_SUBCLASSES = (SOUND_SUBCLASS, WIND_GRAVITY_SUBCLASS)

# --- Declared antennal geometry (STAND-IN; no arena calibration) -----------
# Body frame convention (declared): +x forward, +y to the animal's left, +z up.
# Each aristal deflection axis is a unit vector in this frame. Left and right
# differ in the y sign, which is what produces the bilateral asymmetry of the
# wind/gravity response. These directions are a declared stand-in until an
# arena-calibrated antenna pose exists.
LEFT_ANTENNA_AXIS = np.asarray([0.5, 0.8, 0.3], dtype=np.float64)
RIGHT_ANTENNA_AXIS = np.asarray([0.5, -0.8, 0.3], dtype=np.float64)
LEFT_ANTENNA_AXIS = LEFT_ANTENNA_AXIS / np.linalg.norm(LEFT_ANTENNA_AXIS)
RIGHT_ANTENNA_AXIS = RIGHT_ANTENNA_AXIS / np.linalg.norm(RIGHT_ANTENNA_AXIS)
GRAVITY_WORLD_UNIT = np.asarray([0.0, 0.0, -1.0], dtype=np.float64)  # arena gravity points down

# --- Declared frequency tuning of the sound channel (STAND-IN shape) --------
# MEASURED: the 'auditory' subclass (JO-A/B) encodes near-field sound / the
# ~100-400 Hz courtship song band (Kamikouchi 2009, Yorozu 2009). The connectome
# gives no per-cell best frequency, so the tuning CURVE below is a declared
# Gaussian band centred in that measured band; only its shape is a stand-in.
SOUND_BEST_HZ = 250.0
SOUND_TUNING_SIGMA_HZ = 120.0   # half-max at ~100 Hz and ~400 Hz from the centre band
SOUND_HZ_MIN = 1.0
SOUND_HZ_MAX = 20000.0

# --- Declared transduction gains (STAND-IN; arbitrary stimulus units) -------
# rate = RATE_MAX * x / (x + K), the same saturating first-order rule as the
# olfactory door; K is uncalibrated (no arena-to-antenna force calibration).
GRAVITY_G = 1.0                 # static deflection weight of one g of gravity
WIND_HALF_SATURATION = 1.0      # K for the (wind+gravity) static-deflection input
SOUND_HALF_SATURATION = 1.0     # K for the gated sound-amplitude input
GAIN_STATUS = "uncalibrated_declared_gains; arbitrary stimulus units, no arena-to-antenna force calibration"


def _vec3(value: Any, name: str) -> np.ndarray:
    if isinstance(value, (str, bytes)) or not isinstance(value, (Sequence, np.ndarray)) or len(value) != 3:
        raise ValueError(f"{name} must contain exactly three finite numbers")
    return np.asarray([_finite(item, f"{name}[{i}]") for i, item in enumerate(value)], dtype=np.float64)


def _quat(value: Any, name: str) -> np.ndarray:
    """A unit quaternion (w, x, y, z); (1,0,0,0) is the identity orientation."""
    if isinstance(value, (str, bytes)) or not isinstance(value, (Sequence, np.ndarray)) or len(value) != 4:
        raise ValueError(f"{name} must contain exactly four finite numbers (w, x, y, z)")
    q = np.asarray([_finite(item, f"{name}[{i}]") for i, item in enumerate(value)], dtype=np.float64)
    norm = float(np.linalg.norm(q))
    if norm <= 0:
        raise ValueError(f"{name} must be a non-zero quaternion")
    return q / norm


def world_to_body(quat: np.ndarray, world_vector: np.ndarray) -> np.ndarray:
    """Rotate a world-frame vector into the body frame.

    ``quat`` (w, x, y, z) rotates body vectors to the world frame, so its
    conjugate carries a world vector into the body frame. Standard Hamilton
    rotation v' = q* v q; implemented without a matrix.
    """
    w, x, y, z = quat
    # Rotation matrix R (body->world); we apply its transpose (world->body).
    r = np.asarray([
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)
    return r.T @ np.asarray(world_vector, dtype=np.float64)


def sound_frequency_gain(hz: float) -> float:
    """Declared Gaussian band gate centred on the measured courtship-song band."""
    f = _finite(hz, "sound_hz", low=SOUND_HZ_MIN, high=SOUND_HZ_MAX)
    return float(math.exp(-((f - SOUND_BEST_HZ) / SOUND_TUNING_SIGMA_HZ) ** 2))


@dataclass(frozen=True)
class MechanoStimulus:
    """One step of external air/gravity stimulus.

    wind_vector: air velocity in the arena world frame (arbitrary units), shape (3,).
    sound_amp: near-field sound amplitude, nonnegative scalar (arbitrary units).
    sound_hz: sound frequency in Hz (positive); gates the sound channel.
    body_quat: body orientation quaternion (w, x, y, z), body->world.
    """

    wind_vector: tuple[float, float, float] = (0.0, 0.0, 0.0)
    sound_amp: float = 0.0
    sound_hz: float = SOUND_BEST_HZ
    body_quat: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0)

    @classmethod
    def from_dict(cls, value: Any) -> "MechanoStimulus":
        if not isinstance(value, Mapping):
            raise ValueError("stimulus must be a mapping")
        allowed = {"wind_vector", "sound_amp", "sound_hz", "body_quat", "note"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"stimulus has unknown fields: {sorted(unknown)}")
        fields = {k: value[k] for k in value if k != "note"}
        return cls(**fields)

    def resolved(self) -> dict[str, Any]:
        wind = _vec3(self.wind_vector, "wind_vector")
        amp = _finite(self.sound_amp, "sound_amp", low=0.0)
        hz = _finite(self.sound_hz, "sound_hz", low=SOUND_HZ_MIN, high=SOUND_HZ_MAX)
        quat = _quat(self.body_quat, "body_quat")
        return {"wind": wind, "sound_amp": amp, "sound_hz": hz, "quat": quat}


class JohnstonOrganIndex:
    """Graph indices of Johnston's-organ cells per functional channel and side.

    Built by rule from the annotation columns ``class``, ``type``, ``subclass``,
    ``rootSide`` and ``entryNerve``; nothing is chosen by hand. A cell is a JO
    neuron when class == 'mechanosensory', type starts with 'JO' and it enters
    through the antennal nerve (AN). Head/leg bristles and palp/pharyngeal
    mechanosensors are excluded and counted.
    """

    def __init__(
        self,
        classes: np.ndarray,
        types: np.ndarray,
        subclasses: np.ndarray,
        root_sides: np.ndarray,
        entry_nerves: np.ndarray,
    ) -> None:
        classes = np.asarray(classes).astype(str)
        types = np.asarray(types).astype(str)
        subclasses = np.asarray(subclasses).astype(str)
        sides = np.asarray(root_sides).astype(str)
        nerves = np.asarray(entry_nerves).astype(str)
        shapes = {classes.shape, types.shape, subclasses.shape, sides.shape, nerves.shape}
        if len(shapes) != 1 or classes.ndim != 1:
            raise ValueError("all annotation arrays must be aligned one-dimensional arrays")

        self.neuron_count = int(len(classes))
        mechano = classes == MECHANO_CLASS
        self.mechanosensory_count = int(np.count_nonzero(mechano))
        jo = mechano & np.char.startswith(types, JO_TYPE_PREFIX) & (nerves == ANTENNAL_NERVE)
        self.jo_count = int(np.count_nonzero(jo))
        # JO cells named JO* that do NOT enter through AN (data hygiene count).
        self.jo_non_antennal_count = int(np.count_nonzero(
            mechano & np.char.startswith(types, JO_TYPE_PREFIX) & (nerves != ANTENNAL_NERVE)))
        self.non_jo_mechano_count = self.mechanosensory_count - int(np.count_nonzero(
            mechano & np.char.startswith(types, JO_TYPE_PREFIX)))

        # Per-channel, per-side index arrays. Channel = the measured subclass.
        self._by_channel: dict[str, dict[str, np.ndarray]] = {}
        self.channels = sorted({str(s) for s in np.unique(subclasses[jo]) if str(s)})
        for channel in self.channels:
            member = jo & (subclasses == channel)
            self._by_channel[channel] = {
                "L": np.flatnonzero(member & (sides == "L")).astype(np.int64),
                "R": np.flatnonzero(member & (sides == "R")).astype(np.int64),
                "unknown": np.flatnonzero(member & ~np.isin(sides, SIDES)).astype(np.int64),
            }

        # Anatomical subgroups (JO-A/B/C/E...), for reporting coverage only.
        prefixes = np.array([self._letter_group(t) for t in types], dtype=object)
        self.subgroups: dict[str, int] = {}
        for name in sorted({p for p in prefixes[jo] if p}):
            self.subgroups[name] = int(np.count_nonzero(jo & (prefixes == name)))

    @staticmethod
    def _letter_group(type_name: str) -> str:
        """'JO-EV3' -> 'JO-EV', 'JO-A1' -> 'JO-A'; '' for non-JO types."""
        import re
        m = re.match(r"^(JO-[A-Za-z]+)", str(type_name))
        return m.group(1) if m else ""

    @classmethod
    def from_annotations(cls, root: str | Path, ids: np.ndarray | None = None) -> "JohnstonOrganIndex":
        """Load annotation columns aligned to the retained graph ids.

        Uses scripts.probe_olfactory_route.load_annotations for the type/class
        columns (the shared loader over graph ids), and reads the remaining
        columns (subclass, rootSide, entryNerve) from the same feather.
        """
        import pyarrow.feather as feather
        from scripts.probe_olfactory_route import load_annotations

        base = Path(root)
        if ids is None:
            with np.load(base / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz") as graph:
                ids = np.asarray(graph["ids"])
        ids = np.asarray(ids)
        types, _somaside, classes = load_annotations(base, ids)
        frame = feather.read_table(base / ".runtime/brain/data/annotations.feather").to_pandas()
        frame = frame.set_index("bodyId").reindex(ids)
        subclasses = frame["subclass"].fillna("").astype(str).to_numpy()
        root_sides = frame["rootSide"].fillna("unknown").astype(str).to_numpy()
        entry_nerves = frame["entryNerve"].fillna("").astype(str).to_numpy()
        return cls(classes, types, subclasses, root_sides, entry_nerves)

    def indices(self, channel: str, side: str) -> np.ndarray:
        if channel not in self._by_channel:
            raise KeyError(f"{channel!r} is not a JO channel of this graph")
        if side not in ("L", "R", "unknown"):
            raise KeyError("side must be L, R or unknown")
        return self._by_channel[channel][side]

    def counts(self, channel: str) -> dict[str, int]:
        return {side: int(len(self.indices(channel, side))) for side in ("L", "R", "unknown")}


class AntennalMechanosensation:
    """Turn a MechanoStimulus into a per-neuron current vector over the graph.

    The mapping is entirely declared:
      * wind/gravity channel  <- rectified projection of (wind + g*gravity) onto
        each antenna's deflection axis, one sign per side (tonic static
        deflection, unidirectional; Yorozu 2009). Left and right axes differ,
        so the two antennae report the direction of air flow / tilt.
      * sound channel         <- sound amplitude gated by the frequency-tuning
        curve, delivered symmetrically to both antennae (near-field song is
        phasic and bidirectional; Kamikouchi 2009). No sound direction is
        provided, so left and right receive the same drive.
      * grooming channel      <- never driven by this external stimulus.
    Each channel input x is turned into a rate RATE_MAX*x/(x+K) and then a
    current by the shared isolated-cell inverse.
    """

    def __init__(
        self,
        index: JohnstonOrganIndex,
        *,
        gravity_g: float = GRAVITY_G,
        wind_half_saturation: float = WIND_HALF_SATURATION,
        sound_half_saturation: float = SOUND_HALF_SATURATION,
    ) -> None:
        if not isinstance(index, JohnstonOrganIndex):
            raise ValueError("index must be a JohnstonOrganIndex")
        self.index = index
        self.gravity_g = _finite(gravity_g, "gravity_g", low=0.0)
        self.wind_half_saturation = _finite(wind_half_saturation, "wind_half_saturation", low=0.0)
        self.sound_half_saturation = _finite(sound_half_saturation, "sound_half_saturation", low=0.0)
        if self.wind_half_saturation <= 0 or self.sound_half_saturation <= 0:
            raise ValueError("half-saturation constants must be positive")

    def _rate_current(self, x: float, half: float) -> tuple[float, float]:
        rate = rate_for_concentration(max(0.0, x), half)
        return rate, current_for_rate(rate)

    def current(self, stimulus: Any) -> tuple[np.ndarray, dict[str, Any]]:
        """Per-neuron current (float32, length neuron_count) and a record dict."""
        if isinstance(stimulus, Mapping):
            stimulus = MechanoStimulus.from_dict(stimulus)
        if not isinstance(stimulus, MechanoStimulus):
            raise ValueError("stimulus must be a MechanoStimulus or a mapping")
        resolved = stimulus.resolved()
        wind_body = world_to_body(resolved["quat"], resolved["wind"])
        gravity_body = world_to_body(resolved["quat"], GRAVITY_WORLD_UNIT) * self.gravity_g

        axes = {"L": LEFT_ANTENNA_AXIS, "R": RIGHT_ANTENNA_AXIS}
        gate = sound_frequency_gain(resolved["sound_hz"])
        sound_input = resolved["sound_amp"] * gate

        current = np.zeros(self.index.neuron_count, dtype=np.float32)
        channels: dict[str, Any] = {}
        driven = 0

        for channel in self.index.channels:
            entry: dict[str, Any] = {"cell_counts": self.index.counts(channel), "driven": channel in DRIVEN_SUBCLASSES}
            if channel == WIND_GRAVITY_SUBCLASS:
                per_side: dict[str, dict[str, float]] = {}
                for side in ("L", "R"):
                    static = float(np.dot(wind_body + gravity_body, axes[side]))
                    rate, cur = self._rate_current(static, self.wind_half_saturation)
                    per_side[side] = {"static_deflection": static, "rate_hz": rate, "current": cur}
                    idx = self.index.indices(channel, side)
                    current[idx] = np.float32(cur)
                    driven += int(len(idx))
                # unknown-side wind/gravity cells: mean of the two sides (declared).
                idx_u = self.index.indices(channel, "unknown")
                if len(idx_u):
                    mean_static = 0.5 * (per_side["L"]["static_deflection"] + per_side["R"]["static_deflection"])
                    _r, cur_u = self._rate_current(mean_static, self.wind_half_saturation)
                    current[idx_u] = np.float32(cur_u)
                    driven += int(len(idx_u))
                    per_side["unknown"] = {"static_deflection": mean_static, "current": cur_u}
                entry["input"] = per_side
            elif channel == SOUND_SUBCLASS:
                rate, cur = self._rate_current(sound_input, self.sound_half_saturation)
                for side in ("L", "R", "unknown"):
                    idx = self.index.indices(channel, side)
                    current[idx] = np.float32(cur)
                    driven += int(len(idx))
                entry["input"] = {"sound_amp": resolved["sound_amp"], "frequency_gain": gate,
                                  "gated_amplitude": sound_input, "rate_hz": rate, "current": cur,
                                  "bilateral": "symmetric; no sound direction provided"}
            else:
                entry["input"] = {"note": "not an air/gravity transducer; never driven"}
            channels[channel] = entry

        current = np.ascontiguousarray(current, dtype=np.float32)
        record = {
            "schema": SCHEMA, "model": MODEL,
            "gain_status": GAIN_STATUS,
            "neuron_count": self.index.neuron_count,
            "mechanosensory_count": self.index.mechanosensory_count,
            "jo_count": self.index.jo_count,
            "jo_non_antennal_excluded": self.index.jo_non_antennal_count,
            "non_jo_mechano_excluded": self.index.non_jo_mechano_count,
            "subgroups": self.index.subgroups,
            "channels": channels,
            "driven_cells": int(np.count_nonzero(current)),
            "stimulus": {"wind_vector": resolved["wind"].tolist(), "sound_amp": resolved["sound_amp"],
                         "sound_hz": resolved["sound_hz"], "body_quat": resolved["quat"].tolist(),
                         "wind_in_body": wind_body.tolist(), "gravity_in_body": gravity_body.tolist()},
            "tuning": {"best_hz": SOUND_BEST_HZ, "sigma_hz": SOUND_TUNING_SIGMA_HZ,
                       "curve": "declared Gaussian band centred in the measured 100-400 Hz song band"},
            "transduction": "rate = 200 x/(x+K) Hz; I from the shared isolated-cell inverse; linear below 10 Hz",
            "mapping": {
                "wind_gravity": "rectified projection of (wind + g*gravity_unit) onto each antenna axis; tonic, unidirectional (Yorozu 2009 doi:10.1038/nature07843)",
                "sound": "amplitude gated by frequency tuning; phasic, bidirectional, symmetric (Kamikouchi 2009 doi:10.1038/nature07810)",
                "subclass_source": "connectome subclass column is the measured functional identity",
            },
        }
        return current, record


def stimulus_from_simulation(mj_data: Any, joint_qpos_adr: int = 3) -> dict[str, Any]:
    """Read the body orientation quaternion from a live MuJoCo free-joint qpos.

    A free joint stores position in qpos[0:3] and a (w, x, y, z) quaternion in
    qpos[3:7]. Wind and sound are not simulated by FlyGym and must be supplied
    externally; this helper only lifts the available gravity cue (orientation).
    Untested without a compiled body.
    """
    qpos = np.asarray(mj_data.qpos, dtype=np.float64)
    quat = qpos[joint_qpos_adr:joint_qpos_adr + 4]
    return {"body_quat": [float(v) for v in quat], "wind_vector": [0.0, 0.0, 0.0],
            "sound_amp": 0.0, "sound_hz": SOUND_BEST_HZ,
            "note": "gravity cue only; wind and sound are external and unset"}
