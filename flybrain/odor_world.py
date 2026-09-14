"""Olfactory door: arena odor sources to ORN drive current at two antennae.

Declared in docs/research/2026-09-13-odor-world-spec.md and
benchmarks/odor-world.json before this module ran. Steady still-air diffusion
from point sources, a two-odorant receptor mapping (declared fallback for the
DoOR matrix), a saturating concentration-to-rate rule and the exact inverse of
the retained proxy's isolated-cell rate relation. No learning rule, decoder,
reward, action, cue label or Kenyon cell target takes part.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np


MODEL = "steady_point_source_diffusion_v1"
SCHEMA = "flybrain.odor_world.v1"
MAPPING_STATUS = "minimal_declared_two_odorant_fallback; DoOR 2.0 (doi:10.1038/srep21841) not available offline"
ORN_PREFIX = "ORN_"
ANTENNAL_NERVE = "AN"
SIDES = ("L", "R")
UNKNOWN_SIDE_RULE = "rate at the mean of the two antennal concentrations; declared"
FUNICULUS_BODIES = ("l_funiculus", "r_funiculus")

# Isolated-cell relation of the retained proxy (Shiu et al. 2024,
# doi:10.1038/s41586-024-07763-9): rate = 1000 / (2.2 + 20 ln(I / (I - 7))) Hz.
REFRACTORY_MS = 2.2
MEMBRANE_MS = 20.0
THRESHOLD_CURRENT = 7.0
RATE_MAX_HZ = 200.0
RATE_FLOOR_HZ = 10.0

# Published dedicated-glomerulus ligands; see the spec for the full citations.
ODORANT_RECEPTORS: dict[str, dict[str, Any]] = {
    "cis_vaccenyl_acetate": {
        "receptor": "Or67d",
        "orn_types": ("ORN_DA1",),
        "sources": ("Kurtovic 2007 doi:10.1038/nature05672", "Couto 2005 doi:10.1016/j.cub.2005.07.034"),
    },
    "carbon_dioxide": {
        "receptor": "Gr21a+Gr63a",
        "orn_types": ("ORN_V",),
        "sources": ("Suh 2004 doi:10.1038/nature02980", "Jones 2007 doi:10.1038/nature05466"),
    },
}


def _finite(value: Any, name: str, *, low: float = -math.inf, high: float = math.inf) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return result


def _point(value: Any, name: str) -> tuple[float, float, float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (Sequence, np.ndarray)) or len(value) != 3:
        raise ValueError(f"{name} must contain exactly three finite numbers")
    return tuple(_finite(item, f"{name}[{index}]") for index, item in enumerate(value))  # type: ignore[return-value]


@dataclass(frozen=True)
class OdorSource:
    """One continuous point source of a named odorant in arena millimetres."""

    id: str
    odorant: str
    center_xyz_mm: tuple[float, float, float]
    emission_rate: float = 1.0
    diffusivity_mm2_s: float = 5.0
    source_radius_mm: float = 0.75
    enabled: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip() or len(self.id) > 128:
            raise ValueError("id must be a non-empty string of at most 128 characters")
        if self.odorant not in ODORANT_RECEPTORS:
            raise ValueError(f"odorant {self.odorant!r} has no declared receptor mapping")
        object.__setattr__(self, "center_xyz_mm", _point(self.center_xyz_mm, "center_xyz_mm"))
        object.__setattr__(self, "emission_rate", _finite(self.emission_rate, "emission_rate", low=0.0))
        object.__setattr__(self, "diffusivity_mm2_s", _finite(self.diffusivity_mm2_s, "diffusivity_mm2_s"))
        object.__setattr__(self, "source_radius_mm", _finite(self.source_radius_mm, "source_radius_mm"))
        if self.diffusivity_mm2_s <= 0 or self.source_radius_mm <= 0:
            raise ValueError("diffusivity_mm2_s and source_radius_mm must be positive")
        if not isinstance(self.enabled, (bool, np.bool_)):
            raise ValueError("enabled must be boolean")
        object.__setattr__(self, "enabled", bool(self.enabled))

    def concentration(self, points: np.ndarray) -> np.ndarray:
        """Steady-state C = Q / (4 pi D r), clamped inside the source radius."""

        xyz = np.asarray(points, dtype=np.float64)
        if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
            raise ValueError("sample points must be finite XYZ rows")
        if not self.enabled:
            return np.zeros(len(xyz), dtype=np.float64)
        distance = np.linalg.norm(xyz - np.asarray(self.center_xyz_mm), axis=1)
        radius = np.maximum(distance, self.source_radius_mm)
        return self.emission_rate / (4.0 * math.pi * self.diffusivity_mm2_s * radius)

    def to_record(self) -> dict[str, Any]:
        return {
            "id": self.id, "odorant": self.odorant, "center_xyz_mm": list(self.center_xyz_mm),
            "emission_rate": self.emission_rate, "diffusivity_mm2_s": self.diffusivity_mm2_s,
            "source_radius_mm": self.source_radius_mm, "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, value: Any) -> "OdorSource":
        if not isinstance(value, Mapping):
            raise ValueError("odor source must be a mapping")
        allowed = {"id", "odorant", "center_xyz_mm", "emission_rate", "diffusivity_mm2_s", "source_radius_mm", "enabled", "note"}
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"odor source has unknown fields: {sorted(unknown)}")
        fields = {key: value[key] for key in value if key != "note"}
        if "id" not in fields or "odorant" not in fields or "center_xyz_mm" not in fields:
            raise ValueError("odor source needs id, odorant and center_xyz_mm")
        return cls(**fields)


def rate_for_current(current: float) -> float:
    """Isolated-cell firing rate of the retained proxy under constant current."""

    value = _finite(current, "current")
    if value <= THRESHOLD_CURRENT:
        return 0.0
    return 1000.0 / (REFRACTORY_MS + MEMBRANE_MS * math.log(value / (value - THRESHOLD_CURRENT)))


def current_for_rate(rate: float) -> float:
    """Exact inverse of ``rate_for_current`` above the 10 Hz floor; linear below."""

    value = _finite(rate, "rate", low=0.0, high=RATE_MAX_HZ)
    if value == 0.0:
        return 0.0
    floor_current = _invert(RATE_FLOOR_HZ)
    if value < RATE_FLOOR_HZ:
        return floor_current * value / RATE_FLOOR_HZ
    return _invert(value)


def _invert(rate: float) -> float:
    exponent = (1000.0 / rate - REFRACTORY_MS) / MEMBRANE_MS
    growth = math.exp(exponent)
    return THRESHOLD_CURRENT * growth / (growth - 1.0)


def rate_for_concentration(concentration: float, half_max: float) -> float:
    """Saturating first-order binding: rate = RATE_MAX * c / (c + K)."""

    c = _finite(concentration, "concentration", low=0.0)
    k = _finite(half_max, "half_max")
    if k <= 0:
        raise ValueError("half_max must be positive")
    return RATE_MAX_HZ * c / (c + k)


class ReceptorIndex:
    """Graph indices of antennal ORNs per glomerulus type and root side.

    Built by rule from the annotation columns ``type``, ``rootSide`` and
    ``entryNerve``; nothing is chosen by hand.  Palp-nerve cells are excluded
    from antennal sampling and counted.
    """

    def __init__(self, types: np.ndarray, root_sides: np.ndarray, entry_nerves: np.ndarray) -> None:
        types = np.asarray(types).astype(str)
        sides = np.asarray(root_sides).astype(str)
        nerves = np.asarray(entry_nerves).astype(str)
        if types.ndim != 1 or types.shape != sides.shape or types.shape != nerves.shape:
            raise ValueError("types, root_sides and entry_nerves must be aligned one-dimensional arrays")
        orn = np.char.startswith(types, ORN_PREFIX)
        antennal = orn & (nerves == ANTENNAL_NERVE)
        self.neuron_count = int(len(types))
        self.orn_count = int(np.count_nonzero(orn))
        self.palp_excluded_count = int(np.count_nonzero(orn & ~antennal))
        self.types = sorted(str(value) for value in np.unique(types[antennal]))
        self._by_type: dict[str, dict[str, np.ndarray]] = {}
        for name in self.types:
            member = antennal & (types == name)
            self._by_type[name] = {
                "L": np.flatnonzero(member & (sides == "L")).astype(np.int64),
                "R": np.flatnonzero(member & (sides == "R")).astype(np.int64),
                "unknown": np.flatnonzero(member & ~np.isin(sides, SIDES)).astype(np.int64),
            }

    @classmethod
    def from_annotations(cls, root: str | Path) -> "ReceptorIndex":
        """Load the retained graph ids and annotation columns (needs pyarrow)."""

        import pyarrow.feather as feather

        base = Path(root)
        with np.load(base / ".runtime/brain/source/outputs/doom/malecns_v1/graph.npz") as graph:
            ids = np.asarray(graph["ids"])
        frame = feather.read_table(base / ".runtime/brain/data/annotations.feather").to_pandas()
        frame = frame.set_index("bodyId").reindex(ids)
        return cls(
            frame["type"].fillna("").astype(str).to_numpy(),
            frame["rootSide"].fillna("unknown").astype(str).to_numpy(),
            frame["entryNerve"].fillna("").astype(str).to_numpy(),
        )

    def indices(self, orn_type: str, side: str) -> np.ndarray:
        if orn_type not in self._by_type:
            raise KeyError(f"{orn_type} is not an antennal ORN type of this graph")
        if side not in ("L", "R", "unknown"):
            raise KeyError("side must be L, R or unknown")
        return self._by_type[orn_type][side]

    def counts(self, orn_type: str) -> dict[str, int]:
        return {side: int(len(self.indices(orn_type, side))) for side in ("L", "R", "unknown")}

    def missing_mapped_types(self) -> list[str]:
        mapped = {name for entry in ODORANT_RECEPTORS.values() for name in entry["orn_types"]}
        return sorted(mapped - set(self.types))


def antenna_positions(pose: Any) -> tuple[np.ndarray, np.ndarray]:
    """Validate the two funiculus world positions supplied by the body pose."""

    if not isinstance(pose, Mapping) or not isinstance(pose.get("antennae"), Mapping):
        raise ValueError("body pose must carry an 'antennae' mapping with left and right funiculus positions")
    antennae = pose["antennae"]
    left = np.asarray(_point(antennae.get("left_xyz_mm"), "antennae.left_xyz_mm"), dtype=np.float64)
    right = np.asarray(_point(antennae.get("right_xyz_mm"), "antennae.right_xyz_mm"), dtype=np.float64)
    return left, right


def antenna_positions_from_simulation(mj_model: Any, mj_data: Any, fly_name: str) -> dict[str, Any]:
    """Read the FlyGym funiculus bodies from a live MuJoCo model (untested without a body)."""

    import mujoco

    result: dict[str, Any] = {"mount": "flygym_funiculus_bodies", "calibrated_antenna_pose": False}
    for key, body in zip(("left_xyz_mm", "right_xyz_mm"), FUNICULUS_BODIES):
        name = f"{fly_name}/{body}"
        body_id = int(mujoco.mj_name2id(mj_model, mujoco.mjtObj.mjOBJ_BODY, name))
        if body_id < 0:
            raise RuntimeError(f"body {name!r} is absent from the compiled model")
        result[key] = [float(value) for value in mj_data.xpos[body_id]]
    return {"antennae": result}


def sample_odor(
    sources: Sequence[OdorSource],
    pose: Any,
    receptors: ReceptorIndex,
    half_max: Mapping[str, float],
) -> tuple[np.ndarray, dict[str, Any]]:
    """Current on every graph neuron from the odor field at the two antennae."""

    if not isinstance(sources, Sequence) or isinstance(sources, (str, bytes)):
        raise ValueError("sources must be a sequence of OdorSource")
    if any(not isinstance(source, OdorSource) for source in sources):
        raise ValueError("sources must be a sequence of OdorSource")
    if len({source.id for source in sources}) != len(sources):
        raise ValueError("odor source ids must be unique")
    if not isinstance(receptors, ReceptorIndex):
        raise ValueError("receptors must be a ReceptorIndex")
    if not isinstance(half_max, Mapping):
        raise ValueError("half_max must map each odorant to its half-maximal concentration")
    left, right = antenna_positions(pose)
    points = np.vstack((left, right))

    # Every number is computed and validated before the output is assembled.
    concentration: dict[str, np.ndarray] = {}
    source_records = []
    for source in sources:
        field = source.concentration(points)
        concentration[source.odorant] = concentration.get(source.odorant, np.zeros(2)) + field
        source_records.append({
            **source.to_record(),
            "distance_left_mm": float(np.linalg.norm(left - source.center_xyz_mm)),
            "distance_right_mm": float(np.linalg.norm(right - source.center_xyz_mm)),
            "concentration_left": float(field[0]),
            "concentration_right": float(field[1]),
        })
    per_type: dict[str, np.ndarray] = {}
    for odorant, field in concentration.items():
        if odorant not in half_max:
            raise ValueError(f"half_max has no entry for odorant {odorant!r}")
        for orn_type in ODORANT_RECEPTORS[odorant]["orn_types"]:
            per_type[orn_type] = per_type.get(orn_type, np.zeros(2)) + field
    glomeruli: dict[str, Any] = {}
    drive: list[tuple[np.ndarray, float]] = []
    for orn_type, field in sorted(per_type.items()):
        odorants = [name for name, entry in ODORANT_RECEPTORS.items() if orn_type in entry["orn_types"]]
        k = min(_finite(half_max[name], f"half_max[{name}]") for name in odorants)
        if k <= 0:
            raise ValueError("half_max values must be positive")
        if orn_type not in receptors.types:
            glomeruli[orn_type] = {"present_in_graph": False}
            continue
        values = {
            "L": float(field[0]),
            "R": float(field[1]),
            "unknown": float(0.5 * (field[0] + field[1])),
        }
        rates = {side: rate_for_concentration(value, k) for side, value in values.items()}
        currents = {side: current_for_rate(rate) for side, rate in rates.items()}
        for side in ("L", "R", "unknown"):
            drive.append((receptors.indices(orn_type, side), currents[side]))
        glomeruli[orn_type] = {
            "present_in_graph": True, "odorants": odorants, "half_max": k,
            "concentration": values, "rate_hz": rates, "current": currents,
            "cell_counts": receptors.counts(orn_type),
        }

    current = np.zeros(receptors.neuron_count, dtype=np.float32)
    for indices, value in drive:
        current[indices] = np.float32(value)
    current = np.ascontiguousarray(current, dtype=np.float32)
    record = {
        "schema": SCHEMA, "model": MODEL, "mapping_status": MAPPING_STATUS,
        "antennae": {"left_xyz_mm": left.tolist(), "right_xyz_mm": right.tolist(),
                     "mount": pose.get("antennae", {}).get("mount") if isinstance(pose, Mapping) else None},
        "sources": source_records, "glomeruli": glomeruli,
        "driven_cells": int(np.count_nonzero(current)),
        "palp_orn_excluded": receptors.palp_excluded_count,
        "unknown_side_rule": UNKNOWN_SIDE_RULE,
        "transduction": "rate = 200 c/(c+K) Hz; I = 7 e^x/(e^x-1), x = (1000/rate - 2.2)/20; linear below 10 Hz",
        "plume": "steady still-air point-source diffusion, C = Q/(4 pi D max(r, r0)); no wind, turbulence, reflection or time dependence",
    }
    return current, record


def load_plan(path: str | Path) -> tuple[list[OdorSource], dict[str, float]]:
    """Read the declared sources and half-max constants from a benchmark plan."""

    import json

    with Path(path).open("r", encoding="utf-8") as handle:
        plan = json.load(handle)
    if not isinstance(plan, dict) or plan.get("schema") != "flybrain.odor_world.plan.v1":
        raise ValueError("unsupported odor world plan schema")
    sources = [OdorSource.from_dict(entry) for entry in plan.get("sources", [])]
    half_max = plan.get("transduction", {}).get("half_max_concentration")
    if not isinstance(half_max, dict):
        raise ValueError("plan must declare transduction.half_max_concentration")
    return sources, {str(key): _finite(value, f"half_max[{key}]") for key, value in half_max.items()}


# ---------------------------------------------------------------------------
# Temporal transduction: measured receptor kinetics, adaptation and spike filter
# Declared in docs/research/2026-09-13-odor-world-spec.md, section 6.
# ---------------------------------------------------------------------------

TRANSDUCTION_MODEL = "orco_two_state_adaptive_v1"
# Gorur-Shandilya et al. 2017, eLife, doi:10.7554/eLife.27670, Figure 8 legend
# and Figure 8 supplement 1 (fitted to ab3A LFP responses; PID volt units).
ORCO_ALPHA_PER_S = 12.5      # intrinsic switching rate alpha
ORCO_BETA_PER_S = 1.26       # adaptation rate beta
ORCO_EPSILON_LOW = 0.86      # lower bound epsilon_L on the free-energy difference
ORCO_K_ON = 0.1              # dissociation constant of the active complex (PID V)
ORCO_K_OFF = 400.0           # dissociation constant of the inactive complex (PID V)
ORCO_A0 = 0.5                # adapted activity a0
# Nagel and Wilson 2011, doi:10.1038/nn.2725, Figure 3e: biphasic LFP-to-spike
# filter, negative (odor-driving) lobe larger than the positive lobe, lobes
# about 40 ms apart.  Both numbers are graphical estimates.
SPIKE_FILTER_SLOW_TAU_MS = 40.0
SPIKE_FILTER_SLOW_FRACTION = 0.5
TRANSDUCTION_SUBSTEP_MS = 0.5


def _rest_activity() -> float:
    """Steady receptor activity with no odor and epsilon at its lower bound."""

    return 1.0 / (1.0 + math.exp(ORCO_EPSILON_LOW))


def orco_rates(concentration: np.ndarray, epsilon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Activation and inactivation rates, equations 3 and 4 of the source."""

    s = np.asarray(concentration, dtype=np.float64)
    eps = np.asarray(epsilon, dtype=np.float64)
    shift = math.log(ORCO_K_ON / ORCO_K_OFF)
    bound_inactive = s / (s + ORCO_K_OFF)
    bound_active = s / (s + ORCO_K_ON)
    w_plus = (bound_inactive * ORCO_ALPHA_PER_S / (1.0 + np.exp(eps + shift))
              + (1.0 - bound_inactive) * ORCO_ALPHA_PER_S / (1.0 + np.exp(eps)))
    w_minus = (bound_active * ORCO_ALPHA_PER_S / (1.0 + np.exp(-(eps + shift)))
               + (1.0 - bound_active) * ORCO_ALPHA_PER_S / (1.0 + np.exp(-eps)))
    return w_plus, w_minus


class ORNTransduction:
    """Per-cell receptor activity, adaptation state and spike-filter state.

    Concentration in at each step, firing rate out.  Every constant is a
    published value or a graphical estimate named in the module header; the
    conversion from activity to rate is declared (rest maps to 0 Hz, full
    activation to RATE_MAX_HZ; spontaneous firing is not modelled).
    """

    def __init__(self, cell_count: int) -> None:
        if isinstance(cell_count, bool) or not isinstance(cell_count, (int, np.integer)) or cell_count <= 0:
            raise ValueError("cell_count must be a positive integer")
        self.cell_count = int(cell_count)
        self.activity = np.full(self.cell_count, _rest_activity(), dtype=np.float64)
        self.epsilon = np.full(self.cell_count, ORCO_EPSILON_LOW, dtype=np.float64)
        self.slow = np.zeros(self.cell_count, dtype=np.float64)
        self.elapsed_ms = 0.0

    def step(self, concentration: np.ndarray, step_ms: float) -> np.ndarray:
        """Advance one bin at constant concentration; return rate in Hz per cell."""

        s = np.asarray(concentration, dtype=np.float64)
        if s.shape != (self.cell_count,) or not np.isfinite(s).all() or np.any(s < 0):
            raise ValueError("concentration must be a finite nonnegative vector, one entry per cell")
        duration = _finite(step_ms, "step_ms", low=TRANSDUCTION_SUBSTEP_MS, high=1000.0)
        substeps = int(round(duration / TRANSDUCTION_SUBSTEP_MS))
        if not math.isclose(substeps * TRANSDUCTION_SUBSTEP_MS, duration, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("step_ms must be a multiple of the 0.5 ms integration substep")
        dt = TRANSDUCTION_SUBSTEP_MS / 1000.0
        a = self.activity.copy()
        eps = self.epsilon.copy()
        for _ in range(substeps):
            w_plus, w_minus = orco_rates(s, eps)
            total = w_plus + w_minus
            target = w_plus / total
            a = target + (a - target) * np.exp(-total * dt)          # equation 1, exact for fixed rates
            eps = np.maximum(eps + ORCO_BETA_PER_S * (a - ORCO_A0) * dt, ORCO_EPSILON_LOW)  # equation 2
        rest = _rest_activity()
        signal = (a - rest) / (1.0 - rest)
        decay = math.exp(-duration / SPIKE_FILTER_SLOW_TAU_MS)
        slow = self.slow * decay + signal * (1.0 - decay)
        filtered = signal - SPIKE_FILTER_SLOW_FRACTION * slow
        rate = RATE_MAX_HZ * np.clip(filtered, 0.0, 1.0)
        if not np.isfinite(rate).all():
            raise ValueError("transduction state would become nonfinite")
        self.activity[:] = a
        self.epsilon[:] = eps
        self.slow[:] = slow
        self.elapsed_ms += duration
        return rate

    def state(self) -> dict[str, Any]:
        return {
            "model": TRANSDUCTION_MODEL, "cell_count": self.cell_count, "elapsed_ms": self.elapsed_ms,
            "constants": {
                "alpha_per_s": ORCO_ALPHA_PER_S, "beta_per_s": ORCO_BETA_PER_S,
                "epsilon_low": ORCO_EPSILON_LOW, "k_on": ORCO_K_ON, "k_off": ORCO_K_OFF, "a0": ORCO_A0,
                "spike_filter_slow_tau_ms": SPIKE_FILTER_SLOW_TAU_MS,
                "spike_filter_slow_fraction": SPIKE_FILTER_SLOW_FRACTION,
            },
            "mean_activity": float(self.activity.mean()), "mean_epsilon": float(self.epsilon.mean()),
        }


def currents_for_rates(rates: np.ndarray) -> np.ndarray:
    """Vectorised ``current_for_rate``."""

    values = np.asarray(rates, dtype=np.float64)
    return np.asarray([current_for_rate(float(value)) for value in values.ravel()], dtype=np.float64).reshape(values.shape)


def pulse_concentration(
    times_ms: np.ndarray,
    onset_ms: float,
    duration_ms: float,
    distance_mm: float,
    *,
    emission_rate: float = 1.0,
    diffusivity_mm2_s: float = 5.0,
) -> np.ndarray:
    """Concentration at a fixed point for a source switched on then off.

    Transient continuous-point-source solution of the diffusion equation in
    still air, C(r, t) = Q / (4 pi D r) erfc(r / (2 sqrt(D t))) (Crank 1975,
    chapter 3); the pulse is the on-solution minus the same solution started
    at offset, by linearity.  Rise and decay are governed by diffusion over the
    sampling distance, not by an instantaneous step.
    """

    t = np.asarray(times_ms, dtype=np.float64)
    if t.ndim != 1 or not np.isfinite(t).all():
        raise ValueError("times_ms must be a finite one-dimensional array")
    onset = _finite(onset_ms, "onset_ms", low=0.0)
    duration = _finite(duration_ms, "duration_ms")
    r = _finite(distance_mm, "distance_mm")
    q = _finite(emission_rate, "emission_rate", low=0.0)
    d = _finite(diffusivity_mm2_s, "diffusivity_mm2_s")
    if duration <= 0 or r <= 0 or d <= 0:
        raise ValueError("duration_ms, distance_mm and diffusivity_mm2_s must be positive")
    steady = q / (4.0 * math.pi * d * r)
    erfc = np.vectorize(math.erfc)

    def switched_on(elapsed_ms: np.ndarray) -> np.ndarray:
        seconds = np.maximum(elapsed_ms, 0.0) / 1000.0
        with np.errstate(divide="ignore"):
            argument = np.where(seconds > 0, r / (2.0 * np.sqrt(d * np.maximum(seconds, 1e-300))), np.inf)
        return np.where(seconds > 0, steady * erfc(argument), 0.0)

    return switched_on(t - onset) - switched_on(t - onset - duration)


def pulse_current_sparse(
    receptors: ReceptorIndex,
    orn_type: str,
    onset_ms: float,
    duration_ms: float,
    peak_rate_hz: float,
    step_ms: float = 5.0,
    *,
    tail_ms: float = 1500.0,
    distance_mm: float = 1.0,
    diffusivity_mm2_s: float = 5.0,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Driven cell indices and one float32 current per bin, for one ORN type driven equally on both sides.

    This is the compact form of ``pulse_current_series``: a dense vector per bin
    costs one float per neuron per bin (four gigabytes for ten 3 s series of
    the conditioning probe), while every driven cell receives the same value.

    The concentration time course is the diffusion pulse above at
    ``distance_mm``; its amplitude is set by bisection so that the peak rate
    produced by the measured transduction equals ``peak_rate_hz``.  Every
    antennal cell of the type (L, R and unknown side) receives the same time
    course; palp cells are excluded by the index.
    """

    if not isinstance(receptors, ReceptorIndex):
        raise ValueError("receptors must be a ReceptorIndex")
    if orn_type not in receptors.types:
        raise KeyError(f"{orn_type} is not an antennal ORN type of this graph")
    onset = _finite(onset_ms, "onset_ms", low=0.0)
    duration = _finite(duration_ms, "duration_ms")
    tail = _finite(tail_ms, "tail_ms", low=0.0)
    step = _finite(step_ms, "step_ms", low=TRANSDUCTION_SUBSTEP_MS, high=1000.0)
    peak = _finite(peak_rate_hz, "peak_rate_hz", low=RATE_FLOOR_HZ, high=RATE_MAX_HZ)
    if duration <= 0:
        raise ValueError("duration_ms must be positive")
    bins = int(round((onset + duration + tail) / step))
    if bins <= 0 or not math.isclose(bins * step, onset + duration + tail, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("onset_ms, duration_ms and tail_ms must sum to a whole number of bins")
    times = np.arange(bins) * step
    shape = pulse_concentration(times, onset, duration, distance_mm, emission_rate=1.0,
                                diffusivity_mm2_s=diffusivity_mm2_s)
    if shape.max() <= 0:
        raise ValueError("the pulse never reaches the sampling point within the series")

    def rates_for_scale(scale: float) -> np.ndarray:
        cell = ORNTransduction(1)
        return np.asarray([cell.step(np.asarray([scale * value]), step)[0] for value in shape])

    # Bisection on a monotone declared model; this inverts the model, it fits nothing.
    low, high = 0.0, ORCO_K_ON
    while rates_for_scale(high).max() < peak:
        high *= 2.0
        if high > 1e12:
            raise ValueError("peak_rate_hz is not reachable by the transduction model")
    for _ in range(60):
        middle = 0.5 * (low + high)
        if rates_for_scale(middle).max() < peak:
            low = middle
        else:
            high = middle
    scale = high
    rates = rates_for_scale(scale)
    currents = currents_for_rates(rates)
    indices = np.concatenate([receptors.indices(orn_type, side) for side in ("L", "R", "unknown")])
    values = np.asarray([np.float32(value) for value in currents], dtype=np.float32)  # the per-bin float32 each cell receives
    record = {
        "model": TRANSDUCTION_MODEL, "orn_type": orn_type, "cell_counts": receptors.counts(orn_type),
        "step_ms": step, "bins": bins, "onset_ms": onset, "duration_ms": duration, "tail_ms": tail,
        "distance_mm": distance_mm, "diffusivity_mm2_s": diffusivity_mm2_s,
        "concentration_scale": scale, "peak_concentration": float(scale * shape.max()),
        "peak_rate_hz": float(rates.max()), "peak_bin": int(np.argmax(rates)),
        "rate_hz": [float(value) for value in rates],
        "concentration_time_course": "transient diffusion pulse, C = Q/(4 pi D r) erfc(r / 2 sqrt(D t)), on minus off",
        "bilateral": "equal concentration at both antennae; L, R and unknown-side cells driven alike",
    }
    return indices, values, record


def dense_pulse_row(neuron_count: int, indices: np.ndarray, value: np.float32) -> np.ndarray:
    """The per-bin current vector of a sparse pulse series: zero everywhere but the driven cells."""
    vector = np.zeros(neuron_count, dtype=np.float32)
    vector[indices] = np.float32(value)
    return np.ascontiguousarray(vector, dtype=np.float32)


def pulse_current_series(
    receptors: ReceptorIndex,
    orn_type: str,
    onset_ms: float,
    duration_ms: float,
    peak_rate_hz: float,
    step_ms: float = 5.0,
    *,
    tail_ms: float = 1500.0,
    distance_mm: float = 1.0,
    diffusivity_mm2_s: float = 5.0,
) -> tuple[list[np.ndarray], dict[str, Any]]:
    """Dense current vectors, one per bin (see pulse_current_sparse for the compact form)."""
    indices, values, record = pulse_current_sparse(receptors, orn_type, onset_ms, duration_ms, peak_rate_hz, step_ms,
                                                   tail_ms=tail_ms, distance_mm=distance_mm, diffusivity_mm2_s=diffusivity_mm2_s)
    return [dense_pulse_row(receptors.neuron_count, indices, value) for value in values], record
