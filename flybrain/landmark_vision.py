"""Intersect inferred retinal rays with the arena's finite luminous cylinder.

Geometry is shared with the physics object. Ray angles and the thorax mount
are explicit camera assumptions, not a calibrated model of compound-eye optics.
No target bearing or desired motor command enters the neural decoder.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from flybrain.landmark import LandmarkConfig


MODEL = "finite_cylinder_rays_thorax_uv_v1"


def retinal_rays(uv: np.ndarray) -> np.ndarray:
    """Image-right u maps to body-right; body +Y is left, +Z is up."""
    uv = np.asarray(uv, dtype=np.float64)
    if uv.ndim != 2 or uv.shape[1] != 2 or not np.isfinite(uv).all():
        raise ValueError("Retinal UV must contain finite coordinate pairs")
    if np.any(uv < 0) or np.any(uv > 1):
        raise ValueError("Retinal UV must lie in [0,1]")
    azimuth = (0.5 - uv[:, 0]) * 2 * math.pi
    elevation = (0.5 - uv[:, 1]) * math.pi
    return np.column_stack((np.cos(elevation) * np.cos(azimuth),
                            np.cos(elevation) * np.sin(azimuth), np.sin(elevation)))


def cylinder_hits(origin: np.ndarray, directions: np.ndarray, config: LandmarkConfig) -> np.ndarray:
    """Nearest positive intersection distance, including caps; misses are inf."""
    origin = np.asarray(origin, dtype=np.float64)
    rays = np.asarray(directions, dtype=np.float64)
    if origin.shape != (3,) or not np.isfinite(origin).all():
        raise ValueError("Ray origin must be a finite XYZ position")
    if rays.ndim != 2 or rays.shape[1] != 3 or not np.isfinite(rays).all():
        raise ValueError("Ray directions must be finite XYZ vectors")
    lengths = np.linalg.norm(rays, axis=1)
    if np.any(lengths < 1e-12):
        raise ValueError("Ray directions must be nonzero")
    rays = rays / lengths[:, None]
    offset = origin - np.asarray(config.center_xyz_mm)
    a = np.sum(rays[:, :2] ** 2, axis=1)
    b = 2 * np.sum(rays[:, :2] * offset[:2], axis=1)
    c = float(np.sum(offset[:2] ** 2) - config.radius_mm ** 2)
    discriminant = b * b - 4 * a * c
    result = np.full(len(rays), np.inf)
    side = (a > 1e-14) & (discriminant >= 0)
    root = np.sqrt(np.maximum(discriminant, 0))
    denominator = np.where(side, 2 * a, 1.0)
    for distance in ((-b - root) / denominator, (-b + root) / denominator):
        z = offset[2] + distance * rays[:, 2]
        valid = side & (distance > 1e-9) & (np.abs(z) <= config.height_mm / 2 + 1e-10)
        result = np.where(valid, np.minimum(result, distance), result)
    vertical = np.abs(rays[:, 2]) > 1e-14
    for z in (-config.height_mm / 2, config.height_mm / 2):
        distance = (z - offset[2]) / np.where(vertical, rays[:, 2], 1.0)
        xy = offset[:2] + distance[:, None] * rays[:, :2]
        valid = vertical & (distance > 1e-9) & (np.sum(xy * xy, axis=1) <= config.radius_mm ** 2 + 1e-10)
        result = np.where(valid, np.minimum(result, distance), result)
    return result


def sample_landmark(uv: np.ndarray, environment: dict[str, Any], background: float = 0.0) -> tuple[np.ndarray, dict[str, Any]]:
    if not isinstance(environment, dict) or environment.get("name") != "landmark_arena":
        raise ValueError("The physical landmark arena is not available")
    observation = environment.get("landmark")
    geometry = environment.get("geometry")
    pose = environment.get("sensor_pose")
    if not isinstance(observation, dict) or not isinstance(geometry, dict) or not isinstance(pose, dict):
        raise ValueError("Landmark geometry and measured sensor pose are required")
    config = LandmarkConfig.from_dict(observation.get("config"))
    if geometry.get("verified_matches_config") is not True:
        raise ValueError("Compiled landmark geometry does not match its sensory configuration")
    if (not np.allclose(geometry.get("center_xyz_mm", []), config.center_xyz_mm, rtol=0, atol=1e-9)
            or not math.isclose(float(geometry.get("radius_mm", -1)), config.radius_mm, rel_tol=0, abs_tol=1e-9)
            or not math.isclose(float(geometry.get("height_mm", -1)), config.height_mm, rel_tol=0, abs_tol=1e-9)):
        raise ValueError("Compiled landmark geometry differs from the sensory object")
    rotation = np.asarray(pose.get("rotation_world_from_sensor"), dtype=np.float64)
    if (rotation.shape != (3, 3) or not np.isfinite(rotation).all()
            or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-6, rtol=0)
            or not math.isclose(float(np.linalg.det(rotation)), 1.0, abs_tol=1e-6)):
        raise ValueError("Sensor orientation must be a proper rotation")
    if isinstance(background, bool) or not math.isfinite(background) or not 0 <= background <= 1:
        raise ValueError("Background luminance must lie in [0,1]")
    rays = retinal_rays(uv) @ rotation.T
    distances = cylinder_hits(pose.get("origin_xyz_mm"), rays, config)
    hits = np.isfinite(distances) & config.enabled
    luminance = np.full(len(rays), background, dtype=np.float32)
    luminance[hits] = config.intensity
    return luminance, {
        "model": MODEL, "landmark_id": config.id,
        "ray_count": len(rays), "hit_receptors": int(np.count_nonzero(hits)),
        "nearest_hit_mm": float(np.min(distances[hits])) if hits.any() else None,
        "sensor_mount": pose.get("mount"), "calibrated_eye_pose": False,
        "projection": "azimuth=(0.5-u)*2pi; elevation=(0.5-v)*pi; source inferred overlapping UV",
        "occlusion": "Finite landmark cylinder only; body self-occlusion and other geometry are not modeled",
        "lighting": "Constant assigned surface luminance on intersecting rays; no scattering or spectral optics",
    }
