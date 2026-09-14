"""Validate the thermo/hygro door against the retained MaleCNS graph.

Prints coverage (how many thermosensory and hygrosensory cells, split hot/cold
and moist/dry by the declared VP-glomerulus valences) and runs one synthetic
sample so the current vector and its record are exercised end to end. Run in
.runtime/brain/venv. No learning rule, body or observer participates.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.thermo_hygro import (  # noqa: E402
    ThermoHygroIndex,
    ThermoHygroSource,
    sample_thermo_hygro,
)


def main() -> int:
    index = ThermoHygroIndex.from_annotations(ROOT)
    coverage = index.coverage()
    print(json.dumps({"coverage": coverage}, indent=2))

    # A warm spot and a dry spot near the right antenna; a synthetic pose whose
    # right funiculus sits closer to both sources, so right-side hot and dry
    # cells should be driven harder than the left. Field constants are declared,
    # not fitted; this only exercises the path over the real cell indices.
    pose = {"antennae": {"left_xyz_mm": [-0.2, 0.0, 0.0], "right_xyz_mm": [0.2, 0.0, 0.0],
                         "mount": "synthetic_validation"}}
    sources = [
        ThermoHygroSource("warm_spot", "temperature", (1.0, 0.0, 0.0), amplitude=200.0),
        ThermoHygroSource("dry_spot", "humidity", (1.0, 0.0, 0.0), amplitude=-2000.0),
    ]
    current, record = sample_thermo_hygro(
        sources, pose, index,
        preferred={"temperature": 25.0, "humidity": 70.0},
        ambient={"temperature": 25.0, "humidity": 70.0},
        half_max={"temperature": 3.0, "humidity": 15.0},
    )
    summary = {
        "driven_cells": record["driven_cells"],
        "current_nonzero": int(np.count_nonzero(current)),
        "groups": {name: {"pole": g["pole"], "driven": g["driven"],
                          "rate_hz": {s: round(v, 2) for s, v in g["rate_hz"].items()},
                          "cell_counts": g["cell_counts"]}
                   for name, g in record["groups"].items()},
    }
    print(json.dumps({"sample": summary}, indent=2))

    # A minimal consistency check that the drive respects the declared rules.
    assert current.dtype == np.float32 and current.flags["C_CONTIGUOUS"]
    assert len(current) == index.neuron_count
    for name, g in record["groups"].items():
        if g["pole"] == "ambiguous":
            assert all(v == 0.0 for v in g["current"].values()), name
    print(json.dumps({"checks": "ok"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
