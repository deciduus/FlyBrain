"""Motor-output interface: connectome leg motor neurons to FlyGym leg actuators.

The mirror of flybrain/body_afferents.py. Body afferents map body state onto
sensory neurons as an input current; this maps motor-neuron firing onto the
body's leg joint actuators as an output. Declared before any run
(docs/research/2026-09-14-motor-output-spec.md).

Grounding, from `annotations.feather` restricted to the retained graph ids:
- 500 VNC motor neurons sit in the three leg neuromeres T1, T2, T3, all with a
  somaSide (L or R) and a leg subclass (fl front, ml middle, hl hind).
- Their `type` names the muscle by function ("Ti flexor MN", "Tr extensor MN",
  "Ta depressor MN", coxa rotators, ...). 307 carry a function name that maps
  to one of the body's seven actuated leg joints; the rest are generically
  named (MNxx##) or are wing/haltere/neck muscles with no joint on this body.
FlyGym `make_locomotion_fly` exposes 42 POSITION actuators, 7 per leg
(legs lf lm lh rf rm rh): thorax-coxa yaw/pitch/roll, coxa-trochanterfemur
pitch/roll, trochanterfemur-tibia pitch, tibia-tarsus1 pitch.

The map assigns each function-named leg motor neuron a (leg, dof, sign):
flexor/depressor/adductor/remotor decrease the joint angle (-1), the antagonist
increases it (+1). A joint is driven by the net of its motor neurons' rates
weighted by sign. Unmapped motor neurons are recorded, never guessed.

This module builds the map from annotations only; it does not import FlyGym.
Wiring motor-neuron rate to actuator activation, and running it, is the next
step and belongs in the body-loop driver.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# muscle type name -> (FlyGym DOF suffix, sign). Sign: flexion/depression/adduction/retraction = -1.
MUSCLE_TO_DOF: dict[str, tuple[str, int]] = {
    "Ti flexor MN": ("trochanterfemur-tibia-pitch", -1),
    "Acc. ti flexor MN": ("trochanterfemur-tibia-pitch", -1),
    "Ti extensor MN": ("trochanterfemur-tibia-pitch", +1),
    "Tr flexor MN": ("coxa-trochanterfemur-pitch", -1),
    "Acc. tr flexor MN": ("coxa-trochanterfemur-pitch", -1),
    "Tr extensor MN": ("coxa-trochanterfemur-pitch", +1),
    "Fe reductor MN": ("coxa-trochanterfemur-roll", -1),
    "ltm2-femur MN": ("coxa-trochanterfemur-roll", -1),
    "Ta depressor MN": ("tibia-tarsus1-pitch", -1),
    "Ta levator MN": ("tibia-tarsus1-pitch", +1),
    "ltm1-tibia MN": ("trochanterfemur-tibia-pitch", -1),
    "Sternal anterior rotator MN": ("coxa-yaw", +1),
    "Sternal posterior rotator MN": ("coxa-yaw", -1),
    "Tergopleural/Pleural promotor MN": ("coxa-yaw", +1),
    "Pleural remotor/abductor MN": ("coxa-roll", +1),
    "Sternal adductor MN": ("coxa-roll", -1),
    "Sternotrochanter MN": ("coxa-pitch", -1),
    "Tergotr. MN": ("coxa-pitch", +1),
}
SUBCLASS_TO_LEG = {"fl": "f", "ml": "m", "hl": "h"}
LEG_NEUROMERES = ("T1", "T2", "T3")


@dataclass(frozen=True)
class MotorMapping:
    cell_index: np.ndarray      # graph index of each mapped motor neuron
    actuator: np.ndarray        # FlyGym actuator name it drives (e.g. "lf_trochanterfemur-lf_tibia-pitch")
    sign: np.ndarray            # +1 / -1
    unmapped_leg_cells: int     # leg-neuromere motor neurons with no function-name mapping
    total_leg_cells: int


def _actuator_name(leg: str, dof: str) -> str:
    """FlyGym POSITION actuator name for a leg and DOF suffix."""
    if dof == "coxa-yaw":
        return f"c_thorax-{leg}_coxa-yaw"
    if dof == "coxa-pitch":
        return f"c_thorax-{leg}_coxa-pitch"
    if dof == "coxa-roll":
        return f"c_thorax-{leg}_coxa-roll"
    if dof == "coxa-trochanterfemur-pitch":
        return f"{leg}_coxa-{leg}_trochanterfemur-pitch"
    if dof == "coxa-trochanterfemur-roll":
        return f"{leg}_coxa-{leg}_trochanterfemur-roll"
    if dof == "trochanterfemur-tibia-pitch":
        return f"{leg}_trochanterfemur-{leg}_tibia-pitch"
    if dof == "tibia-tarsus1-pitch":
        return f"{leg}_tibia-{leg}_tarsus1-pitch"
    raise ValueError(f"unknown dof {dof}")


def build_motor_map(types: np.ndarray, subclass: np.ndarray, neuromere: np.ndarray,
                    side: np.ndarray, superclass: np.ndarray) -> MotorMapping:
    """Map leg motor neurons to FlyGym leg actuators from annotation fields only."""
    is_leg_mn = (superclass == "vnc_motor") & np.isin(neuromere, LEG_NEUROMERES)
    idx, act, sgn = [], [], []
    unmapped = 0
    for i in np.flatnonzero(is_leg_mn):
        m = MUSCLE_TO_DOF.get(str(types[i]))
        leg = SUBCLASS_TO_LEG.get(str(subclass[i]))
        s = str(side[i])
        if m is None or leg is None or s not in ("L", "R"):
            unmapped += 1
            continue
        dof, sign = m
        idx.append(int(i))
        act.append(_actuator_name(s.lower() + leg, dof))
        sgn.append(sign)
    return MotorMapping(np.asarray(idx, dtype=np.int64), np.asarray(act, dtype=object),
                        np.asarray(sgn, dtype=np.int8), unmapped, int(is_leg_mn.sum()))
