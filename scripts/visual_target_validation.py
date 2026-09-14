"""Validate the visual bearing->retina door over the real MaleCNS graph.

Loads NativeBrain, splits brain.retina into left/right eyes by the pinned
rootSide map, then places a sugar spot to the fly's LEFT and to its RIGHT and
prints that the left/right retinal drive flips with target side. No brain step,
learning, body, or motor decode runs here -- only the sensory door is exercised.

Run in the brain venv:
    .runtime/brain/venv/Scripts/python.exe scripts/visual_target_validation.py
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from flybrain.brain_probe import import_native_brain
from flybrain.visual_target import VisualTargetField, load_retina_side_map


def main() -> int:
    src = ROOT / ".runtime/brain/source"
    graph = src / "outputs/doom/malecns_v1/graph.npz"
    NB = import_native_brain(src, src / "outputs/doom/libneural.dll")
    brain = NB(str(graph))
    retina = np.asarray(brain.retina, dtype=np.int64).reshape(-1)
    n = int(np.asarray(brain.ids).size)

    _, sides = load_retina_side_map(str(ROOT / "outputs/brain-setup/retina-root-sides.json"))
    if sides.size != retina.size:
        raise SystemExit(f"side map ({sides.size}) not aligned to brain.retina ({retina.size})")

    field = VisualTargetField(retina, sides)  # labels L / R
    cov = field.coverage()
    print(f"coverage: retina={cov['retina_neurons']} left(L)={cov['left_retina_neurons']} "
          f"right(R)={cov['right_retina_neurons']} unassigned={cov['unassigned_retina_neurons']}")

    # Fly at origin, heading +X (identity yaw quaternion w,x,y,z = 1,0,0,0).
    fly_pos = (0.0, 0.0, 0.8)
    fly_quat = (1.0, 0.0, 0.0, 0.0)
    dist = 28.0  # mm, matching the chemotaxis sugar distance
    ahead = 0.5  # rad off the forward axis
    left_target = (dist * np.cos(ahead), dist * np.sin(ahead), 0.8)   # +Y => left
    right_target = (dist * np.cos(ahead), -dist * np.sin(ahead), 0.8)  # -Y => right

    for name, tgt in (("target LEFT", left_target), ("target RIGHT", right_target)):
        b = field.bearing(tgt, fly_pos, fly_quat)
        vec = field.neuron_current(n, tgt, fly_pos, fly_quat)
        left_drive = float(vec[field.left_nodes].sum())
        right_drive = float(vec[field.right_nodes].sum())
        side = "LEFT-eye" if left_drive > right_drive else "RIGHT-eye"
        print(f"{name:>12}: azimuth={np.degrees(b['relative_azimuth_rad']):+6.1f} deg  "
              f"L_drive={left_drive:8.1f}  R_drive={right_drive:8.1f}  -> stronger {side}")

    # Clean-flip check: left target drives the left eye harder, right the right.
    lv = field.neuron_current(n, left_target, fly_pos, fly_quat)
    rv = field.neuron_current(n, right_target, fly_pos, fly_quat)
    flips = (lv[field.left_nodes].sum() > lv[field.right_nodes].sum()
             and rv[field.right_nodes].sum() > rv[field.left_nodes].sum())
    print(f"left/right visual drive cleanly reflects target side: {bool(flips)}")
    return 0 if flips else 1


if __name__ == "__main__":
    raise SystemExit(main())
