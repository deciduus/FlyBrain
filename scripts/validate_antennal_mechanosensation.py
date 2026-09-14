"""Build the Johnston's-organ door over the real MaleCNS graph and report coverage.

Run in .runtime/brain/venv. No learning rule, body or observer participates;
this only builds the index and drives it with a few declared stimuli.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.antennal_mechanosensation import (
    AntennalMechanosensation,
    JohnstonOrganIndex,
    MechanoStimulus,
)


def main() -> None:
    index = JohnstonOrganIndex.from_annotations(ROOT)
    print(f"graph neurons: {index.neuron_count}")
    print(f"mechanosensory cells: {index.mechanosensory_count} (JO + head/leg bristles + pharyngeal)")
    print(f"Johnston's organ cells mapped (class=mechanosensory, type JO*, nerve AN): {index.jo_count}")
    print(f"  excluded JO* not via antennal nerve: {index.jo_non_antennal_count}")
    print("channels (connectome subclass, L/R/unknown):")
    for channel in index.channels:
        c = index.counts(channel)
        print(f"  {channel:14s} L={c['L']:4d} R={c['R']:4d} unknown={c['unknown']:4d}  total={sum(c.values())}")
    print("anatomical subgroups (JO-A/B/C/E ...):")
    for name, n in index.subgroups.items():
        print(f"  {name:10s} {n}")

    door = AntennalMechanosensation(index)
    # Level body, wind from the animal's left, 250 Hz song at the song best-freq.
    stim = MechanoStimulus(wind_vector=(0.0, 1.0, 0.0), sound_amp=1.0, sound_hz=250.0,
                           body_quat=(1.0, 0.0, 0.0, 0.0))
    current, record = door.current(stim)
    print(f"\ndriven cells for sample stimulus: {record['driven_cells']}")
    print(f"sound frequency gain at 250 Hz: {record['channels']['auditory']['input']['frequency_gain']:.3f}")
    wg = record["channels"]["wind_gravity"]["input"]
    print(f"wind_gravity static deflection L={wg['L']['static_deflection']:+.3f} R={wg['R']['static_deflection']:+.3f} (bilateral asymmetry)")
    # A silent stimulus (still air, 5 kHz far off the song band) drives nothing on sound.
    silent = MechanoStimulus(wind_vector=(0.0, 0.0, 0.0), sound_amp=1.0, sound_hz=5000.0)
    _, rec2 = door.current(silent)
    print(f"sound gain at 5000 Hz (off band): {rec2['channels']['auditory']['input']['frequency_gain']:.4f}")
    print("\nrecord keys:", ", ".join(record.keys()))


if __name__ == "__main__":
    main()
