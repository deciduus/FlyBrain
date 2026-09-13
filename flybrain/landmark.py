"""Pure geometry contract for one visible cylindrical landmark.

This module deliberately stops at a geometry-derived luminance proxy.  It does
not model fly optics, rewards, plasticity, motor control, or a learned policy.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Sequence


SOURCE_LABEL = "geometry_derived_luminance_proxy"
_TWO_PI = 2.0 * math.pi


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be a finite number.")
    return result


def _point(value: Any, name: str) -> tuple[float, float, float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 3:
        raise ValueError(f"{name} must contain exactly three finite numbers.")
    return tuple(_finite(item, f"{name}[{index}]") for index, item in enumerate(value))  # type: ignore[return-value]


def _wrap_angle(angle: float) -> float:
    """Wrap an angle to [-pi, pi)."""

    return (angle + math.pi) % _TWO_PI - math.pi


@dataclass(frozen=True)
class LandmarkConfig:
    """Validated immutable configuration for one cylindrical landmark."""

    id: str
    center_xyz_mm: tuple[float, float, float] = (12.0, 8.0, 1.5)
    radius_mm: float = 0.75
    height_mm: float = 3.0
    intensity: float = 1.0
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("id must be a non-empty string.")
        if len(self.id) > 128:
            raise ValueError("id must contain at most 128 characters.")
        object.__setattr__(self, "center_xyz_mm", _point(self.center_xyz_mm, "center_xyz_mm"))
        radius = _finite(self.radius_mm, "radius_mm")
        height = _finite(self.height_mm, "height_mm")
        intensity = _finite(self.intensity, "intensity")
        if radius <= 0.0:
            raise ValueError("radius_mm must be greater than zero.")
        if height <= 0.0:
            raise ValueError("height_mm must be greater than zero.")
        if not 0.0 <= intensity <= 1.0:
            raise ValueError("intensity must be between 0 and 1.")
        if not isinstance(self.enabled, bool):
            raise ValueError("enabled must be a boolean.")
        object.__setattr__(self, "radius_mm", radius)
        object.__setattr__(self, "height_mm", height)
        object.__setattr__(self, "intensity", intensity)

    @classmethod
    def from_dict(cls, value: Any) -> "LandmarkConfig":
        if not isinstance(value, dict):
            raise ValueError("landmark config must be a JSON object.")
        allowed = {"id", "center_xyz_mm", "radius_mm", "height_mm", "intensity", "enabled"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown landmark config fields: {sorted(unknown)}")
        if "id" not in value:
            raise ValueError("landmark config requires id.")
        return cls(
            id=value["id"],
            center_xyz_mm=value.get("center_xyz_mm", (12.0, 8.0, 1.5)),
            radius_mm=value.get("radius_mm", 0.75),
            height_mm=value.get("height_mm", 3.0),
            intensity=value.get("intensity", 1.0),
            enabled=value.get("enabled", True),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "center_xyz_mm": list(self.center_xyz_mm),
            "radius_mm": self.radius_mm,
            "height_mm": self.height_mm,
            "intensity": self.intensity,
            "enabled": self.enabled,
        }


@dataclass(frozen=True)
class LandmarkObservation:
    """Geometry-only observation of a landmark from a fly pose."""

    source: str
    calibrated_fly_optics: bool
    config: dict[str, Any]
    fly_xyz_mm: tuple[float, float, float]
    fly_heading_rad: float
    absolute_bearing_rad: float | None
    relative_azimuth_rad: float | None
    horizontal_distance_mm: float
    angular_half_width_rad: float
    elevation_rad: float
    inside_radius: bool
    visible: bool
    luminance_proxy: float
    reward: bool
    plasticity: bool

    def to_record(self) -> dict[str, Any]:
        record = dict(self.__dict__)
        record["fly_xyz_mm"] = list(self.fly_xyz_mm)
        return record

    def to_json(self) -> str:
        return json.dumps(self.to_record(), allow_nan=False, sort_keys=True)


class CylindricalLandmark:
    """Sense one configured landmark from an XYZ position and world heading."""

    def __init__(self, config: LandmarkConfig) -> None:
        if not isinstance(config, LandmarkConfig):
            raise TypeError("config must be a LandmarkConfig.")
        self._config = config

    @property
    def config(self) -> LandmarkConfig:
        return self._config

    def sense(self, fly_xyz_mm: Sequence[float], world_heading_rad: float) -> LandmarkObservation:
        fly = _point(fly_xyz_mm, "fly_xyz_mm")
        heading = _finite(world_heading_rad, "world_heading_rad")
        dx = self._config.center_xyz_mm[0] - fly[0]
        dy = self._config.center_xyz_mm[1] - fly[1]
        dz = self._config.center_xyz_mm[2] - fly[2]
        horizontal = math.hypot(dx, dy)
        if horizontal > 0.0:
            absolute = math.atan2(dy, dx)
            relative = _wrap_angle(absolute - heading)
        else:
            # Coincident XY has no defined bearing. Never invent a direction.
            absolute = None
            relative = None
        # Tangent angle to the circular cross section, not the angle to a
        # flat image plane placed at the cylinder center.
        half_width = math.asin(min(1.0, self._config.radius_mm / horizontal)) if horizontal else math.pi / 2
        elevation = math.atan2(dz, horizontal)
        visible = bool(self._config.enabled)
        return LandmarkObservation(
            source=SOURCE_LABEL,
            calibrated_fly_optics=False,
            config=self._config.to_record(),
            fly_xyz_mm=fly,
            fly_heading_rad=heading,
            absolute_bearing_rad=absolute,
            relative_azimuth_rad=relative,
            horizontal_distance_mm=horizontal,
            angular_half_width_rad=half_width,
            elevation_rad=elevation,
            inside_radius=horizontal <= self._config.radius_mm,
            visible=visible,
            luminance_proxy=self._config.intensity if visible else 0.0,
            reward=False,
            plasticity=False,
        )
