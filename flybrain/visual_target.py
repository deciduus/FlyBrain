"""Visual target bearing -> bilateral retinal drive (declared stand-in for rendered vision).

The chemotaxis loop drives the left/right antennal ORNs by the odor
concentration at each side and lets the brain's left-right projection-neuron
difference steer the walk. This module is the visual analogue of that sensory
door: given a target at a world position and the fly's pose, it computes the
target's bearing in the fly's visual field and drives the LEFT vs RIGHT
photoreceptors (``brain.retina``, split by annotation ``rootSide``) so a
downstream left-right visual signal can steer toward the target.

It is deliberately a BEARING-based bilateral drive, NOT rendered ommatidial
vision. The angle to the target sets how much current each eye's retina
receives; there is no per-facet ray, no acceptance kernel, no phototransduction
adaptation, and no occlusion. The fuller path is the analytic ray-vs-cylinder
retinal projection in ``flybrain/landmark_vision.py`` (which still lacks a
calibrated eye pose per ``docs/research/2026-09-13-compound-eye-calibration.md``)
and, beyond that, the FlyGym rendered hex readout. This module is the minimal
honest bridge that makes a visual left/right steering signal available now, and
declares itself as such. No reward, plasticity, decoder, or motor rule runs
here; the caller owns the turn, exactly as in ``scripts/chemotaxis_assay.py``.

The bearing convention matches the rest of the stack: body +X is forward, +Y is
left, and a positive relative azimuth means the target is to the fly's LEFT
(see ``flybrain/photoreceptor.py:ray_azimuth_deg`` and
``flybrain/landmark.py`` ``relative_azimuth_rad``).
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np


MODEL = "bearing_bilateral_retina_drive_v1"
SIDE_SOURCE = "MaleCNS v1.0 annotations.rootSide, aligned to NativeBrain.retina"
STAND_IN = (
    "Bearing-based bilateral drive; a declared stand-in for rendered ommatidial "
    "vision. No facet rays, acceptance angle, adaptation, or occlusion. See "
    "flybrain/landmark_vision.py for the analytic ray-vs-object projection and "
    "docs/research/2026-09-14-vision-loop-spec.md for boundaries."
)


def _finite(value: Any, name: str, *, low: float = -math.inf, high: float = math.inf) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return result


def _vec3(value: Any, name: str) -> np.ndarray:
    arr = np.asarray(value, dtype=np.float64).reshape(-1)
    if arr.shape != (3,) or not np.isfinite(arr).all():
        raise ValueError(f"{name} must be three finite numbers (x, y, z) in mm")
    return arr


def heading_frame(quat: Sequence[float]) -> tuple[np.ndarray, np.ndarray]:
    """Body forward (+X) and left (+Y) unit vectors in the world XY plane.

    Uses the same (w, x, y, z) yaw extraction as scripts/chemotaxis_assay.py so
    the visual door shares one pose convention with the smell door.
    """

    q = np.asarray(quat, dtype=np.float64).reshape(-1)
    if q.shape != (4,) or not np.isfinite(q).all():
        raise ValueError("quat must be four finite numbers (w, x, y, z)")
    w, x, y, z = (float(v) for v in q)
    fx = 1.0 - 2.0 * (y * y + z * z)
    fy = 2.0 * (x * y + w * z)
    norm = math.hypot(fx, fy)
    if norm < 1e-9:
        raise ValueError("quat yaw is degenerate; no forward direction in the XY plane")
    fx, fy = fx / norm, fy / norm
    # +90 degrees from forward in the XY plane is body-left (+Y).
    return np.array([fx, fy]), np.array([-fy, fx])


class VisualTargetField:
    """Split ``brain.retina`` into left/right eyes and turn a target pose into drive.

    Parameters
    ----------
    retina_indexes:
        ``brain.retina`` -- node indices of the retained R1-R6 photoreceptors,
        in their native retina order.
    retina_sides:
        Per-retina-neuron side label aligned to ``retina_indexes`` (one entry
        each, same length and order). Values compared against ``left_label`` /
        ``right_label``; anything else is unassigned and never driven.
    left_label, right_label:
        Annotation side strings for the two eyes (default "L"/"R", the
        rootSide values in outputs/brain-setup/retina-root-sides.json).
    peak_current:
        Drive at a full-hemifield target, in the same proxy current units as the
        chemotaxis ODOR_DRIVE (declared, not measured).
    """

    def __init__(
        self,
        retina_indexes: Sequence[int],
        retina_sides: Sequence[str],
        *,
        left_label: str = "L",
        right_label: str = "R",
        peak_current: float = 12.0,
    ) -> None:
        retina = np.asarray(retina_indexes, dtype=np.int64).reshape(-1)
        if retina.ndim != 1 or not retina.size:
            raise ValueError("retina_indexes must be a non-empty 1-D index array")
        if retina.min() < 0:
            raise ValueError("retina_indexes must be nonnegative node indices")
        sides = np.asarray(retina_sides, dtype=str).reshape(-1)
        if sides.shape != retina.shape:
            raise ValueError("retina_sides must align one-to-one with retina_indexes")
        if not isinstance(left_label, str) or not isinstance(right_label, str) or left_label == right_label:
            raise ValueError("left_label and right_label must be distinct non-empty strings")
        self.peak_current = _finite(peak_current, "peak_current", low=0.0, high=1e6)
        self.retina = retina
        self.retina_sides = sides
        self.left_label = left_label
        self.right_label = right_label
        # Offsets into retina order (for the returned per-retina vector) and the
        # corresponding node indices into the full graph (for scatter).
        self.left_offsets = np.flatnonzero(sides == left_label).astype(np.int64)
        self.right_offsets = np.flatnonzero(sides == right_label).astype(np.int64)
        if not self.left_offsets.size or not self.right_offsets.size:
            observed = sorted(set(sides.tolist()))
            raise ValueError(
                f"labels {left_label!r}/{right_label!r} did not both select retinal "
                f"neurons; observed sides {observed}"
            )
        self.left_nodes = retina[self.left_offsets]
        self.right_nodes = retina[self.right_offsets]

    # -- geometry ---------------------------------------------------------

    def bearing(self, target_xyz: Sequence[float], fly_pos: Sequence[float],
                fly_quat: Sequence[float]) -> dict[str, Any]:
        """Relative azimuth of the target (positive = to the fly's left) and side weights.

        The horizontal offset from the fly to the target is projected onto the
        body forward and left axes. ``relative_azimuth_rad`` is atan2(left,
        forward); it is None only when the target is directly overhead/under the
        fly with no horizontal offset (no defined bearing -- never invented).
        The per-eye weights are ``0.5 * (1 +/- sin(azimuth))``, so a target dead
        ahead splits evenly and a target fully to one side drives that eye alone.
        """

        target = _vec3(target_xyz, "target_xyz")
        pos = _vec3(fly_pos, "fly_pos")
        forward, left = heading_frame(fly_quat)
        offset = target[:2] - pos[:2]
        horizontal = float(np.hypot(offset[0], offset[1]))
        if horizontal < 1e-9:
            return {
                "relative_azimuth_rad": None,
                "horizontal_distance_mm": horizontal,
                "elevation_rad": math.copysign(math.pi / 2, float(target[2] - pos[2])) if target[2] != pos[2] else 0.0,
                "left_weight": 0.5,
                "right_weight": 0.5,
                "forward_component": 0.0,
            }
        forward_component = float(np.dot(offset, forward))
        left_component = float(np.dot(offset, left))
        azimuth = math.atan2(left_component, forward_component)
        s = math.sin(azimuth)
        return {
            "relative_azimuth_rad": azimuth,
            "horizontal_distance_mm": horizontal,
            "elevation_rad": math.atan2(float(target[2] - pos[2]), horizontal),
            "left_weight": 0.5 * (1.0 + s),
            "right_weight": 0.5 * (1.0 - s),
            "forward_component": forward_component,
        }

    # -- drive ------------------------------------------------------------

    def retina_current(self, target_xyz: Sequence[float], fly_pos: Sequence[float],
                       fly_quat: Sequence[float], *, contrast: float = 1.0) -> np.ndarray:
        """Per-retina-neuron drive in retina order (length == len(brain.retina)).

        Every left-eye photoreceptor gets ``peak_current * contrast *
        left_weight`` and every right-eye one the right weight; unassigned
        retinal neurons stay at zero. ``contrast`` scales magnitude (a brighter
        or darker spot against the background); its sign is preserved so a dark
        target on a bright field can be passed as a negative contrast.
        """

        c = _finite(contrast, "contrast", low=-1e6, high=1e6)
        bearing = self.bearing(target_xyz, fly_pos, fly_quat)
        vec = np.zeros(self.retina.size, dtype=np.float64)
        scale = self.peak_current * c
        vec[self.left_offsets] = scale * bearing["left_weight"]
        vec[self.right_offsets] = scale * bearing["right_weight"]
        return vec

    def neuron_current(self, n_neurons: int, target_xyz: Sequence[float], fly_pos: Sequence[float],
                      fly_quat: Sequence[float], *, contrast: float = 1.0) -> np.ndarray:
        """Full-graph current vector (length n_neurons) with the retinal drive scattered in.

        Mirrors how scripts/chemotaxis_assay.py builds a background-length vector
        and adds sensory current at the ORN node indices; the caller can add
        this to a background current and step the brain.
        """

        if isinstance(n_neurons, bool) or not isinstance(n_neurons, (int, np.integer)) or n_neurons <= 0:
            raise ValueError("n_neurons must be a positive integer")
        if int(self.retina.max()) >= int(n_neurons):
            raise ValueError("retina node index exceeds n_neurons")
        vec = self.retina_current(target_xyz, fly_pos, fly_quat, contrast=contrast)
        full = np.zeros(int(n_neurons), dtype=np.float64)
        full[self.retina] = vec
        return full

    def coverage(self) -> dict[str, Any]:
        return {
            "model": MODEL,
            "side_source": SIDE_SOURCE,
            "stand_in": STAND_IN,
            "retina_neurons": int(self.retina.size),
            "left_label": self.left_label,
            "right_label": self.right_label,
            "left_retina_neurons": int(self.left_offsets.size),
            "right_retina_neurons": int(self.right_offsets.size),
            "unassigned_retina_neurons": int(self.retina.size - self.left_offsets.size - self.right_offsets.size),
            "peak_current": self.peak_current,
            "bearing_convention": "+X forward, +Y left; positive relative_azimuth means target on the fly's left",
        }


def load_retina_side_map(path: str) -> tuple[np.ndarray, np.ndarray]:
    """Read outputs/brain-setup/retina-root-sides.json -> (offsets, side labels).

    Returns the per-retina-neuron side labels in retina order, ready to pass to
    ``VisualTargetField(brain.retina, sides)``. The file is declared aligned to
    ``NativeBrain.retina`` (schema field ``aligned_to``); this checks the offsets
    are the complete 0..N-1 range so the alignment is not assumed silently.
    """

    import json

    data = json.loads(open(path, encoding="utf-8").read())
    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("retina side map has no items")
    offsets = np.asarray([int(row["retina_offset"]) for row in items], dtype=np.int64)
    sides = np.asarray([str(row["root_side"]) for row in items], dtype=str)
    order = np.argsort(offsets, kind="stable")
    offsets, sides = offsets[order], sides[order]
    if not np.array_equal(offsets, np.arange(offsets.size)):
        raise ValueError("retina side map offsets are not a complete 0..N-1 range")
    return offsets, sides
