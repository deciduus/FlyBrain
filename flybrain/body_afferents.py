"""Declared mapping from FlyGym body state to retained-graph sensory neurons.

The body currently receives neural drive through the gait adapter but reports
nothing back into the graph.  This module builds the reverse interface: a
per-step, C-contiguous float32 current vector over every graph neuron, in
which annotated leg mechanosensory populations receive current derived from
measured body quantities.

Every rule here is declared in docs/research/2026-09-13-body-afferents-spec.md
before any run.  Population membership comes only from annotation fields
(class, subclass, entryNerve, somaSide with rootSide fallback); no cell is
chosen by hand.  Sensory tuning follows the cited physiology; the peak firing
rate is a declared, unmeasured parameter.  Nothing in this module is a
calibrated transduction model.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np


SCHEMA = "flybrain.body_afferents.v1"

# Annotation classes considered by this interface.
PROPRIOCEPTIVE_CLASS = "mechanosensory_proprioceptive"
TACTILE_CLASS = "mechanosensory_tactile"

# MaleCNS/MANC entry nerves that carry leg afferents, keyed to FlyGym leg
# position letters (f: front/T1, m: middle/T2, h: hind/T3).
LEG_NERVES = {"ProLN": "f", "MesoLN": "m", "MetaLN": "h"}
SIDE_LETTERS = {"L": "l", "R": "r"}
LEG_IDS = ("lf", "lm", "lh", "rf", "rm", "rh")

# Subclass strings as written in annotations.feather.
CHORDOTONAL = "chordotonal organ"
CAMPANIFORM = "campaniform sensilla"
HAIR_PLATE = "hair plate"
BRISTLE = "mechanosensory bristle"
LEG_SUBCLASS = "leg"

# Femoral chordotonal organ (FeCO) driver-line counts reported by Mamiya,
# Gurung and Tuthill 2018 (Neuron 100:636, doi 10.1016/j.neuron.2018.09.009):
# claw (tonic position) ~20 cells, club (phasic bidirectional movement and
# vibration) ~30 cells, hook (phasic directional movement) 3 cells.  The
# annotations do not label these subtypes, so the population rate is a
# count-weighted mixture rather than a per-cell assignment.
FECO_CLAW_CELLS = 20.0
FECO_CLUB_CELLS = 30.0
FECO_HOOK_CELLS = 3.0
_FECO_LABELED = FECO_CLAW_CELLS + FECO_CLUB_CELLS + FECO_HOOK_CELLS
POSITION_WEIGHT = FECO_CLAW_CELLS / _FECO_LABELED
MOVEMENT_WEIGHT = (FECO_CLUB_CELLS + FECO_HOOK_CELLS) / _FECO_LABELED

# Claw neurons are silent near 90 degrees and increase roughly linearly toward
# full flexion (~18 degrees) or extension (~180 degrees) (Mamiya 2018, ramp-and-
# hold results).  The swing speed used to span walking speeds was 360 deg/s.
CLAW_NULL_ANGLE_DEG = 90.0
CLAW_HALF_RANGE_DEG = 90.0
MOVEMENT_REFERENCE_DEG_S = 360.0

# Isolated-cell current-to-rate relation used across FlyBrain probes:
# rate = 1000 / (2.2 + 20 ln(I / (I - 7))) Hz for I > 7, else 0.
RATE_REFRACTORY_MS = 2.2
RATE_TAU_MS = 20.0
RATE_THRESHOLD_CURRENT = 7.0

# Declared, not measured: the two-photon sources report calcium, not spike
# rates, so the peak rate at full drive is an explicit model parameter.
DEFAULT_PEAK_RATE_HZ = 100.0


def isolated_rate_hz(current: float) -> float:
    """Firing rate of one isolated model cell under constant current."""
    if current <= RATE_THRESHOLD_CURRENT:
        return 0.0
    return 1000.0 / (
        RATE_REFRACTORY_MS
        + RATE_TAU_MS * math.log(current / (current - RATE_THRESHOLD_CURRENT))
    )


def current_for_rate(rate_hz: np.ndarray | float) -> np.ndarray:
    """Invert isolated_rate_hz elementwise; a zero rate maps to zero current."""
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


@dataclass(frozen=True)
class BodyAfferentSample:
    """Body quantities for one step, ordered by LEG_IDS.

    femur_tibia_angle_deg: anatomical femur-tibia angle measured from body
        frames (180 = straight leg), shape (6,).
    femur_tibia_velocity_deg_s: hinge angular velocity of the same joint, (6,).
    leg_load_fraction: ground reaction force on the leg divided by body weight, (6,).
    leg_contact: whether any ground contact acts on the tibia or tarsus of the leg, (6,).
    """

    femur_tibia_angle_deg: np.ndarray
    femur_tibia_velocity_deg_s: np.ndarray
    leg_load_fraction: np.ndarray
    leg_contact: np.ndarray

    def validate(self) -> None:
        for name in ("femur_tibia_angle_deg", "femur_tibia_velocity_deg_s", "leg_load_fraction"):
            value = np.asarray(getattr(self, name), dtype=np.float64)
            if value.shape != (6,) or not np.all(np.isfinite(value)):
                raise ValueError(f"{name} must be six finite values")
        if np.asarray(self.leg_contact).shape != (6,):
            raise ValueError("leg_contact must have six entries")
        if np.any(np.asarray(self.leg_load_fraction) < 0):
            raise ValueError("leg_load_fraction must be nonnegative")


def _columns(annotations: Any) -> dict[str, np.ndarray]:
    """Accept a pandas DataFrame or a mapping of column name to sequence."""
    names = list(annotations.columns) if hasattr(annotations, "columns") else list(annotations.keys())
    columns = {name: np.asarray(list(annotations[name]), dtype=object) for name in names}
    lengths = {value.size for value in columns.values()}
    if len(lengths) > 1:
        raise ValueError("annotation columns must have equal length")
    return columns


def _text(columns: dict[str, np.ndarray], name: str, order: np.ndarray, count: int) -> np.ndarray:
    """Column values aligned to graph order; missing rows and nulls become ''."""
    out = np.full(count, "", dtype=object)
    if name not in columns:
        return out
    values = columns[name]
    keep = order >= 0
    picked = values[order[keep]]
    text = np.array(
        ["" if v is None or (isinstance(v, float) and math.isnan(v)) else str(v) for v in picked],
        dtype=object,
    )
    out[keep] = text
    return out


class BodyAfferentMap:
    """Population membership and per-step current for the retained graph."""

    def __init__(
        self,
        graph_ids: np.ndarray,
        annotations: Any,
        *,
        peak_rate_hz: float = DEFAULT_PEAK_RATE_HZ,
    ) -> None:
        ids = np.asarray(graph_ids)
        if ids.ndim != 1 or ids.size == 0:
            raise ValueError("graph_ids must be a nonempty one-dimensional array")
        if len(np.unique(ids)) != ids.size:
            raise ValueError("graph_ids must be unique")
        if not math.isfinite(peak_rate_hz) or peak_rate_hz <= 0:
            raise ValueError("peak_rate_hz must be positive and finite")
        columns = _columns(annotations)
        if "bodyId" not in columns:
            raise ValueError("annotations must carry a bodyId column")
        self.n = int(ids.size)
        self.peak_rate_hz = float(peak_rate_hz)

        # Graph order is authoritative; the first annotation row per bodyId wins.
        body_ids = np.asarray([int(v) for v in columns["bodyId"]], dtype=np.int64)
        unique_ids, first_rows = np.unique(body_ids, return_index=True)
        positions = np.searchsorted(unique_ids, ids)
        positions = np.clip(positions, 0, max(unique_ids.size - 1, 0))
        found = unique_ids.size > 0
        matched = found & (unique_ids[positions] == ids) if found else np.zeros(ids.size, dtype=bool)
        order = np.where(matched, first_rows[positions], -1)
        classes = _text(columns, "class", order, self.n)
        subclasses = _text(columns, "subclass", order, self.n)
        nerves = _text(columns, "entryNerve", order, self.n)
        soma_sides = _text(columns, "somaSide", order, self.n)
        root_sides = _text(columns, "rootSide", order, self.n)
        sides = np.where(soma_sides != "", soma_sides, root_sides)

        mechano = np.isin(classes, [PROPRIOCEPTIVE_CLASS, TACTILE_CLASS])
        self.candidate_count = int(np.count_nonzero(mechano))
        members_by_name: dict[str, list[int]] = {}
        self.population_channel: dict[str, str] = {}
        unmapped: dict[str, int] = {}

        for index in np.flatnonzero(mechano):
            cls, sub, nerve, side = classes[index], subclasses[index], nerves[index], sides[index]
            leg_letter = LEG_NERVES.get(nerve)
            side_letter = SIDE_LETTERS.get(side)
            channel = self._channel(cls, sub)
            if leg_letter is None or side_letter is None or channel is None:
                reason = self._unmapped_reason(cls, sub, nerve, leg_letter, side_letter)
                unmapped[reason] = unmapped.get(reason, 0) + 1
                continue
            name = f"{side_letter}{leg_letter}:{channel}"
            members_by_name.setdefault(name, []).append(int(index))
            self.population_channel[name] = channel

        self.populations: dict[str, np.ndarray] = {
            name: np.asarray(sorted(members), dtype=np.int64)
            for name, members in sorted(members_by_name.items())
        }
        self.unmapped = dict(sorted(unmapped.items()))
        self.mapped_count = int(sum(len(v) for v in self.populations.values()))
        self._leg_index = {leg: i for i, leg in enumerate(LEG_IDS)}

    @staticmethod
    def _channel(cls: str, sub: str) -> str | None:
        if cls == PROPRIOCEPTIVE_CLASS:
            if sub == CHORDOTONAL:
                return "chordotonal"
            if sub == CAMPANIFORM:
                return "campaniform"
            return None
        if cls == TACTILE_CLASS and sub in (BRISTLE, LEG_SUBCLASS):
            return "tactile"
        return None

    @staticmethod
    def _unmapped_reason(cls, sub, nerve, leg_letter, side_letter) -> str:
        label = f"{cls}/{sub or 'none'} via {nerve or 'no nerve'}"
        if leg_letter is None:
            return f"{label}: not a leg nerve"
        if side_letter is None:
            return f"{label}: no side"
        if cls == PROPRIOCEPTIVE_CLASS and sub == HAIR_PLATE:
            return f"{label}: joint excursion reference unavailable"
        return f"{label}: organ not identified"

    # Channel drives are dimensionless in [0, 1]; each is derived from the
    # cited tuning, not fitted to any outcome.
    @staticmethod
    def chordotonal_drive(angle_deg: np.ndarray, velocity_deg_s: np.ndarray) -> np.ndarray:
        position = np.clip(np.abs(angle_deg - CLAW_NULL_ANGLE_DEG) / CLAW_HALF_RANGE_DEG, 0.0, 1.0)
        movement = np.clip(np.abs(velocity_deg_s) / MOVEMENT_REFERENCE_DEG_S, 0.0, 1.0)
        return POSITION_WEIGHT * position + MOVEMENT_WEIGHT * movement

    @staticmethod
    def campaniform_drive(load_fraction: np.ndarray) -> np.ndarray:
        return np.clip(load_fraction, 0.0, 1.0)

    @staticmethod
    def tactile_drive(contact: np.ndarray) -> np.ndarray:
        return np.asarray(contact, dtype=bool).astype(np.float64)

    def leg_drives(self, sample: BodyAfferentSample) -> dict[str, np.ndarray]:
        sample.validate()
        return {
            "chordotonal": self.chordotonal_drive(
                np.asarray(sample.femur_tibia_angle_deg, dtype=np.float64),
                np.asarray(sample.femur_tibia_velocity_deg_s, dtype=np.float64),
            ),
            "campaniform": self.campaniform_drive(np.asarray(sample.leg_load_fraction, dtype=np.float64)),
            "tactile": self.tactile_drive(sample.leg_contact),
        }

    def current(self, sample: BodyAfferentSample) -> np.ndarray:
        """Return a fresh C-contiguous float32 current vector over all neurons."""
        drives = self.leg_drives(sample)
        current = np.zeros(self.n, dtype=np.float32)
        for name, members in self.populations.items():
            leg, channel = name.split(":")
            drive = float(drives[channel][self._leg_index[leg]])
            if drive <= 0.0:
                continue
            current[members] = np.float32(current_for_rate(self.peak_rate_hz * drive))
        contiguous = np.ascontiguousarray(current, dtype=np.float32)
        assert contiguous.flags.c_contiguous and contiguous.shape == (self.n,)
        return contiguous

    def summary(self) -> dict[str, Any]:
        by_channel: dict[str, int] = {}
        for name, members in self.populations.items():
            channel = self.population_channel[name]
            by_channel[channel] = by_channel.get(channel, 0) + int(len(members))
        return {
            "schema": SCHEMA,
            "neuron_count": self.n,
            "candidate_count": self.candidate_count,
            "mapped_count": self.mapped_count,
            "unmapped_count": self.candidate_count - self.mapped_count,
            "peak_rate_hz": self.peak_rate_hz,
            "peak_current": float(current_for_rate(self.peak_rate_hz)),
            "rate_relation": "rate_hz = 1000 / (2.2 + 20 ln(I / (I - 7))) for I > 7, else 0",
            "channels": {
                "chordotonal": {
                    "body_quantities": ["femur_tibia_angle_deg", "femur_tibia_velocity_deg_s"],
                    "rule": "drive = (20/53) clip(|angle - 90| / 90) + (33/53) clip(|velocity| / 360)",
                    "cells": by_channel.get("chordotonal", 0),
                },
                "campaniform": {
                    "body_quantities": ["leg_load_fraction"],
                    "rule": "drive = clip(ground reaction force along gravity / body weight)",
                    "cells": by_channel.get("campaniform", 0),
                },
                "tactile": {
                    "body_quantities": ["leg_contact"],
                    "rule": "drive = 1 while the tibia or tarsus of the leg touches the ground",
                    "cells": by_channel.get("tactile", 0),
                },
            },
            "populations": {name: int(len(members)) for name, members in self.populations.items()},
            "unmapped": self.unmapped,
            "not_modeled": [
                "club vibration frequency (no vibration source in the simulator)",
                "hook flexion/extension direction selectivity (no subtype labels)",
                "rapid/slow adaptation of campaniform, bristle and hair-plate neurons",
                "wing, haltere, notum, neck and abdominal afferents (no body joints or forces exposed)",
            ],
        }


LEG_CONTACT_LINKS = ("tibia", "tarsus1", "tarsus2", "tarsus3", "tarsus4", "tarsus5")


class FlyGymBodyAfferentReader:
    """Measure BodyAfferentSample values from a FlyGym/MuJoCo simulation.

    Independent of the gait controller: the femur-tibia angle comes from body
    frames, the joint velocity from the hinge qvel, and the leg load from a
    contact pass over every tibia and tarsus geom against the ground.
    """

    def __init__(self, sim: Any, fly: Any) -> None:
        import mujoco

        self._mujoco = mujoco
        model = sim.mj_model
        fly_name = fly.name
        bodyseg_cls = type(fly).BODY_SEGMENT_CLASS
        body_order = fly.get_bodysegs_order()
        body_ids = sim._internal_bodyids_by_fly[fly_name]

        def body_id(segment: str) -> int:
            return int(body_ids[body_order.index(bodyseg_cls(segment))])

        self._sim = sim
        self._femur = np.array([body_id(f"{leg}_trochanterfemur") for leg in LEG_IDS], dtype=np.int32)
        self._tibia = np.array([body_id(f"{leg}_tibia") for leg in LEG_IDS], dtype=np.int32)
        self._tarsus = np.array([body_id(f"{leg}_tarsus1") for leg in LEG_IDS], dtype=np.int32)
        dof_addresses = []
        for leg in LEG_IDS:
            joint_name = f"{fly_name}/{leg}_trochanterfemur-{leg}_tibia-pitch"
            joint_id = int(mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, joint_name))
            if joint_id < 0:
                raise RuntimeError(f"MuJoCo joint {joint_name!r} was not found.")
            dof_addresses.append(int(model.jnt_dofadr[joint_id]))
        self._qvel_addresses = np.asarray(dof_addresses, dtype=np.int32)

        geom_by_segment = sim._internal_geomid_by_bodyseg_by_fly[fly_name]
        self._geom_to_leg = np.full(model.ngeom, -1, dtype=np.int32)
        for leg_idx, leg in enumerate(LEG_IDS):
            for link in LEG_CONTACT_LINKS:
                segment = bodyseg_cls(f"{leg}_{link}")
                if segment in geom_by_segment:
                    self._geom_to_leg[geom_by_segment[segment]] = leg_idx
        self._ground_geom = np.zeros(model.ngeom, dtype=np.bool_)
        self._ground_geom[sim._internal_ground_geom_ids] = True
        self._wrench = np.empty(6, dtype=np.float64)
        self.forces = np.zeros((6, 3), dtype=np.float64)

        gravity = float(np.linalg.norm(model.opt.gravity))
        thorax_id = body_id("c_thorax")
        self.body_weight = float(model.body_subtreemass[thorax_id]) * gravity
        if not self.body_weight > 0:
            raise RuntimeError("Body weight must be positive to normalise leg load.")
        self.gravity_up = -np.asarray(model.opt.gravity, dtype=np.float64) / gravity

    def _accumulate_leg_forces(self) -> None:
        """World-frame ground reaction force on each leg, summed over its geoms."""
        data = self._sim.mj_data
        self.forces.fill(0.0)
        contacts = data.contact
        for contact_id in range(data.ncon):
            if contacts.exclude[contact_id]:
                continue
            geom1 = int(contacts.geom1[contact_id])
            geom2 = int(contacts.geom2[contact_id])
            leg = int(self._geom_to_leg[geom1])
            sign = -1.0
            if leg >= 0:
                if not self._ground_geom[geom2]:
                    continue
            else:
                leg = int(self._geom_to_leg[geom2])
                sign = 1.0
                if leg < 0 or not self._ground_geom[geom1]:
                    continue
            self._mujoco.mj_contactForce(self._sim.mj_model, data, contact_id, self._wrench)
            frame = contacts.frame[contact_id]
            for axis in range(3):
                world_force = (
                    frame[axis] * self._wrench[0]
                    + frame[3 + axis] * self._wrench[1]
                    + frame[6 + axis] * self._wrench[2]
                )
                self.forces[leg, axis] += sign * world_force

    def read(self) -> BodyAfferentSample:
        data = self._sim.mj_data
        femur = data.xpos[self._femur]
        tibia = data.xpos[self._tibia]
        tarsus = data.xpos[self._tarsus]
        proximal = femur - tibia
        distal = tarsus - tibia
        cosine = np.einsum("ij,ij->i", proximal, distal) / (
            np.linalg.norm(proximal, axis=1) * np.linalg.norm(distal, axis=1)
        )
        angle_deg = np.degrees(np.arccos(np.clip(cosine, -1.0, 1.0)))
        velocity_deg_s = np.degrees(data.qvel[self._qvel_addresses])
        self._accumulate_leg_forces()
        normal = self.forces @ self.gravity_up
        load_fraction = np.clip(normal, 0.0, None) / self.body_weight
        contact = np.linalg.norm(self.forces, axis=1) > 0.0
        return BodyAfferentSample(
            femur_tibia_angle_deg=angle_deg,
            femur_tibia_velocity_deg_s=velocity_deg_s,
            leg_load_fraction=load_fraction,
            leg_contact=contact,
        )
