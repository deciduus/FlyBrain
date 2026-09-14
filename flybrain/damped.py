"""Damped NativeBrain: the pinned LIF graph plus universal depression and adaptation.

Declared in docs/research/2026-09-13-damping-spec.md. The pinned NativeBrain
holds the graph and state; this module adds the per-neuron resource and
adaptation arrays and steps the whole model through the FlyBrain damped kernel
with a caller-supplied current vector. It does not touch DOOMFLY's encoder.
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
KERNEL_SOURCE = ROOT / "flybrain/native/kernel_damped.cpp"
KERNEL_BINARY = ROOT / ".runtime/brain/flybrain-native/libneural_damped.dll"

# Stage 1 constants: Nagel & Wilson 2014 fast-component fit (doi:10.1038/nn.3895).
DEPRESS_FACTOR = 0.77
TAU_REC_MS = 1006.0

_library: Any = None


def load_kernel(binary: Path = KERNEL_BINARY) -> Any:
    """Load the damped kernel only if its binary matches the reviewed source."""
    global _library
    if _library is not None:
        return _library
    record = json.loads(binary.with_suffix(".dll.json").read_text(encoding="utf-8"))
    if record["kernel_source_sha256"] != hashlib.sha256(KERNEL_SOURCE.read_bytes()).hexdigest():
        raise RuntimeError("Damped kernel binary was built from a different source; run scripts/build_damped_kernel.py")
    if record["binary_sha256"] != hashlib.sha256(binary.read_bytes()).hexdigest():
        raise RuntimeError("Damped kernel binary does not match its build record")
    library = ctypes.CDLL(str(binary))
    function = library.neural_advance_damped
    function.argtypes = ([ctypes.c_int] + [ctypes.c_void_p] * 11 + [ctypes.c_int, ctypes.c_float] +
                         [ctypes.c_void_p] * 5 + [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float, ctypes.c_float,
                                                  ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_void_p,
                                                  ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.c_void_p, ctypes.c_float, ctypes.c_float, ctypes.c_void_p, ctypes.c_float, ctypes.c_float,
                                                  ctypes.c_float, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
                                                  ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_float])
    function.restype = None
    _library = function
    return function


class Damping:
    """Per-neuron damping state attached to one pinned NativeBrain."""

    def __init__(self, brain: Any, *, depress_factor: float = DEPRESS_FACTOR, tau_rec_ms: float = TAU_REC_MS,
                 adapt_b: float = 0.0, tau_adapt_ms: float = 100.0) -> None:
        for name, value, low, high in (("depress_factor", depress_factor, 0.0, 1.0), ("tau_rec_ms", tau_rec_ms, 0.1, 1e6),
                                        ("adapt_b", adapt_b, 0.0, 1e3), ("tau_adapt_ms", tau_adapt_ms, 0.1, 1e6)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{name} must be a finite number in [{low}, {high}]")
        if adapt_b != 0.0 and tau_adapt_ms == 20.0:
            raise ValueError("tau_adapt_ms must differ from the 20 ms membrane time constant")
        if float(brain.dt) != 0.1:
            raise ValueError("damping supports only the audited 0.1 ms clock")
        self.brain = brain
        self.depress_factor = float(depress_factor)
        self.tau_rec_ms = float(tau_rec_ms)
        self.adapt_b = float(adapt_b)
        self.tau_adapt_ms = float(tau_adapt_ms)
        n = int(brain.n)
        self.resource = np.ones(n, dtype=np.float32)
        self.resource_time = np.zeros(n, dtype=np.int64)
        self.adapt = np.zeros(n, dtype=np.float32)
        self.gap_cells = np.zeros(0, dtype=np.int32)
        self.gap_ptr = np.zeros(1, dtype=np.int64)
        self.gap_post = np.zeros(0, dtype=np.int32)
        self.gap_coef = np.zeros(0, dtype=np.float32)
        self.gap_current = np.zeros(n, dtype=np.float32)
        self.slow_flag = np.zeros(int(len(brain.weight)), dtype=np.uint8)
        self.slow_fraction = 0.0
        self.tau_slow_ms = 400.0
        self.g2 = np.zeros(n, dtype=np.float32)
        self.adapt_b_cell = None  # optional per-neuron increment (float32, n); None means the scalar adapt_b
        self.v_floor = -1.0e9  # off unless declared via set_inhibitory_floor
        self.slow_conductance = 0.0  # >0 turns the slow inhibitory variable into a conductance (per unit weight)
        self.slow_conductance_max = 0.0  # >0 caps that conductance (measured resting tone)
        self.presyn_edge = None
        self.ln_cell = None
        self.ln_trace = np.zeros(3, dtype=np.float32)
        self.presyn = {"tau_rise_ms": 25.0, "tau_decay_ms": 1500.0, "f_min": 0.25, "l_half_hz": 0.0, "ln_count": 0.0}
        self.graded_cells = np.zeros(0, dtype=np.int32)
        self.graded_flag = np.zeros(n, dtype=np.uint8)
        self.graded_rate = 0.0
        self.kernel = load_kernel()

    def set_graded_cells(self, indices: np.ndarray, rate_per_unit_per_ms: float) -> dict[str, float]:
        """Declare non-spiking cells whose outputs release continuously: weight * rate * (v - rest) per ms."""
        cells = np.unique(np.asarray(indices, dtype=np.int64).ravel())
        if len(cells) == 0 or cells.min() < 0 or cells.max() >= int(self.brain.n):
            raise ValueError("graded cell indices must be valid and non-empty")
        if isinstance(rate_per_unit_per_ms, bool) or not math.isfinite(rate_per_unit_per_ms) or not 0 < rate_per_unit_per_ms <= 10:
            raise ValueError("rate_per_unit_per_ms must lie in (0, 10]")
        self.graded_cells = np.ascontiguousarray(cells, dtype=np.int32)
        self.graded_flag = np.zeros(int(self.brain.n), dtype=np.uint8); self.graded_flag[cells] = 1
        self.graded_rate = float(rate_per_unit_per_ms)
        return {"graded_cells": int(len(cells)), "graded_rate": self.graded_rate}

    def set_slow_conductance_cap(self, g_max: float) -> dict[str, float]:
        if isinstance(g_max, bool) or not math.isfinite(g_max) or g_max <= 0:
            raise ValueError("g_max must be positive and finite")
        self.slow_conductance_max = float(g_max)
        return {"slow_conductance_max": self.slow_conductance_max}

    def set_presynaptic_inhibition(self, edge_indices: np.ndarray, ln_indices: np.ndarray, *, l_half_hz: float,
                                   f_min: float = 0.25, tau_rise_ms: float = 25.0, tau_decay_ms: float = 1500.0) -> dict[str, float]:
        """Divisive presynaptic inhibition: flagged edges deliver weight * f, with f driven by the
        population rate of the flagged local neurons (Hz per cell) through a 25 ms rise and a slow decay."""
        edges = np.asarray(edge_indices, dtype=np.int64).ravel()
        lns = np.asarray(ln_indices, dtype=np.int64).ravel()
        n, m = int(self.brain.n), int(len(self.brain.weight))
        if len(edges) == 0 or edges.min() < 0 or edges.max() >= m or len(lns) == 0 or lns.min() < 0 or lns.max() >= n:
            raise ValueError("presynaptic inhibition needs valid non-empty edge and local-neuron index sets")
        for name, value, lo, hi in (("l_half_hz", l_half_hz, 0.01, 1000.0), ("f_min", f_min, 0.0, 1.0),
                                    ("tau_rise_ms", tau_rise_ms, 0.1, 1e4), ("tau_decay_ms", tau_decay_ms, 0.1, 1e5)):
            if isinstance(value, bool) or not math.isfinite(value) or not lo <= value <= hi:
                raise ValueError(f"{name} must lie in [{lo}, {hi}]")
        self.presyn_edge = np.zeros(m, dtype=np.uint8); self.presyn_edge[edges] = 1
        self.ln_cell = np.zeros(n, dtype=np.uint8); self.ln_cell[lns] = 1
        self.ln_trace = np.zeros(3, dtype=np.float32); self.ln_trace[2] = 1.0
        self.presyn = {"tau_rise_ms": float(tau_rise_ms), "tau_decay_ms": float(tau_decay_ms), "f_min": float(f_min),
                       "l_half_hz": float(l_half_hz), "ln_count": float(len(np.unique(lns)))}
        return {"presyn_edges": int(len(np.unique(edges))), "ln_cells": int(len(np.unique(lns))), **self.presyn}

    def set_slow_conductance(self, per_unit: float) -> dict[str, float]:
        """Treat the slow inhibitory variable as a conductance relative to leak: G = -g2 * per_unit,
        reversal at the inhibitory floor (which must be set)."""
        if isinstance(per_unit, bool) or not math.isfinite(per_unit) or per_unit <= 0 or per_unit > 10:
            raise ValueError("per_unit must be a positive finite number up to 10")
        if self.v_floor < -80.0:
            raise ValueError("set_inhibitory_floor must be declared before conductance mode")
        self.slow_conductance = float(per_unit)
        return {"slow_conductance_per_unit": self.slow_conductance, "reversal": self.v_floor}

    def set_inhibitory_floor(self, v_floor: float) -> dict[str, float]:
        """Lowest membrane potential synaptic input may reach (stand-in for the GABA reversal potential)."""
        if isinstance(v_floor, bool) or not math.isfinite(v_floor) or not -80.0 <= v_floor < -52.0:
            raise ValueError("v_floor must lie below the -52 resting potential and above -80")
        self.v_floor = float(v_floor)
        return {"v_floor": self.v_floor}

    def set_adaptation_per_cell(self, increments: np.ndarray) -> dict[str, float]:
        """Per-neuron adaptation increments (declared per measured cell class); overrides the scalar."""
        values = np.ascontiguousarray(np.asarray(increments, dtype=np.float32))
        if values.shape != (int(self.brain.n),) or not np.isfinite(values).all() or np.any(values < 0) or np.any(values > 1e3):
            raise ValueError("per-cell increments must be a finite nonnegative float32 vector over all neurons")
        if self.tau_adapt_ms == 20.0:
            raise ValueError("tau_adapt_ms must differ from the 20 ms membrane time constant")
        self.adapt_b_cell = values
        return {"cells_with_adaptation": int((values > 0).sum()), "max_increment": float(values.max()),
                "mean_increment": float(values.mean())}

    def set_slow_inhibition(self, edge_indices: np.ndarray, fraction: float, tau_ms: float) -> dict[str, float]:
        """Route a fraction of the flagged edges' (negative) weight through a slow synaptic variable.

        Declared for the GABA-B share on projection neurons (Wilson and Laurent
        2005). Flagged edges must carry negative weight. Replaces any previous
        declaration.
        """
        edges = np.asarray(edge_indices, dtype=np.int64).ravel()
        if len(edges) == 0 or edges.min() < 0 or edges.max() >= len(self.brain.weight):
            raise ValueError("slow inhibition edge indices must be valid and non-empty")
        if np.any(self.brain.weight[edges] > 0):
            raise ValueError("slow inhibition edges must carry non-positive weight")
        if isinstance(fraction, bool) or not 0.0 < float(fraction) <= 1.0:
            raise ValueError("fraction must lie in (0, 1]")
        if isinstance(tau_ms, bool) or not math.isfinite(tau_ms) or tau_ms <= 0.1 or tau_ms == 20.0:
            raise ValueError("tau_ms must be positive and differ from the 20 ms membrane time constant")
        self.slow_flag = np.zeros(int(len(self.brain.weight)), dtype=np.uint8)
        self.slow_flag[edges] = 1
        self.slow_fraction = float(fraction)
        self.tau_slow_ms = float(tau_ms)
        self.g2 = np.zeros(int(self.brain.n), dtype=np.float32)
        return {"slow_edges": int(len(np.unique(edges))), "fraction": self.slow_fraction, "tau_ms": self.tau_slow_ms}

    def set_gap_junctions(self, source: np.ndarray, target: np.ndarray, coefficient: np.ndarray) -> dict[str, int]:
        """Declare subthreshold electrical coupling: target receives c*(v_source - v_target).

        Pass both directions for a symmetric junction. Coefficients are measured
        coupling ratios in (0, 1). Replaces any previous declaration.
        """
        source = np.asarray(source, dtype=np.int64).ravel()
        target = np.asarray(target, dtype=np.int64).ravel()
        coefficient = np.asarray(coefficient, dtype=np.float64).ravel()
        n = int(self.brain.n)
        if not (len(source) == len(target) == len(coefficient)) or len(source) == 0:
            raise ValueError("gap junction arrays must be non-empty and aligned")
        if source.min() < 0 or target.min() < 0 or source.max() >= n or target.max() >= n or np.any(source == target):
            raise ValueError("gap junction indices must be distinct valid neurons")
        if not np.isfinite(coefficient).all() or np.any(coefficient <= 0) or np.any(coefficient >= 1):
            raise ValueError("coupling coefficients must lie in (0, 1)")
        order = np.argsort(target, kind="stable")
        target, source, coefficient = target[order], source[order], coefficient[order]
        cells, starts = np.unique(target, return_index=True)
        self.gap_cells = np.ascontiguousarray(cells, dtype=np.int32)
        self.gap_ptr = np.ascontiguousarray(np.append(starts, len(target)), dtype=np.int64)
        self.gap_post = np.ascontiguousarray(source, dtype=np.int32)
        self.gap_coef = np.ascontiguousarray(coefficient, dtype=np.float32)
        self.gap_current = np.zeros(n, dtype=np.float32)
        return {"coupled_cells": int(len(cells)), "gap_edges": int(len(target))}

    def parameters(self) -> dict[str, float]:
        return {"depress_factor": self.depress_factor, "tau_rec_ms": self.tau_rec_ms,
                "adapt_b": self.adapt_b, "tau_adapt_ms": self.tau_adapt_ms,
                "gap_coupled_cells": int(len(self.gap_cells)), "gap_edges": int(len(self.gap_post)),
                "slow_edges": int(self.slow_flag.sum()), "slow_fraction": self.slow_fraction, "tau_slow_ms": self.tau_slow_ms,
                "adapt_per_cell": self.adapt_b_cell is not None, "v_floor": self.v_floor,
                "slow_conductance": self.slow_conductance, "slow_conductance_max": self.slow_conductance_max,
                "presyn": self.presyn_edge is not None, "presyn_l_half_hz": self.presyn["l_half_hz"],
                "presyn_f_min": self.presyn["f_min"], "presyn_tau_rise_ms": self.presyn["tau_rise_ms"],
                "presyn_tau_decay_ms": self.presyn["tau_decay_ms"],
                "graded_cells": int(len(self.graded_cells)), "graded_rate": self.graded_rate}

    def step_with_current(self, external_current: np.ndarray, duration_ms: float = 5.0) -> tuple[np.ndarray, float]:
        brain = self.brain
        if not isinstance(external_current, np.ndarray) or external_current.dtype != np.float32:
            raise ValueError("external_current must be a float32 numpy array")
        if external_current.shape != (int(brain.n),) or not external_current.flags.c_contiguous:
            raise ValueError("external_current must be C-contiguous with one entry per neuron")
        if not np.isfinite(external_current).all():
            raise ValueError("external_current must be finite")
        quotient = float(duration_ms) / float(brain.dt)
        steps = int(round(quotient))
        if steps < 1 or not math.isclose(quotient, steps, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("duration_ms must be a positive exact multiple of dt")
        brain.drive[:] = external_current
        brain.counts.fill(0)
        clock = np.asarray([brain.cursor], dtype=np.int64)
        arrays = [brain.ptr, brain.post, brain.weight, brain.v, brain.g, brain.refractory, brain.drive,
                  brain.previous_drive, brain.queue, brain.queue_count, clock]
        started = time.perf_counter()
        self.kernel(brain.n, *[value.ctypes.data for value in arrays], steps, brain.dt,
                    *[value.ctypes.data for value in (brain.counts, brain.active, brain.active_flag, brain.nactive, brain.last)],
                    self.resource.ctypes.data, self.resource_time.ctypes.data, self.depress_factor, self.tau_rec_ms,
                    self.adapt.ctypes.data, self.adapt_b, self.tau_adapt_ms,
                    None if self.adapt_b_cell is None else self.adapt_b_cell.ctypes.data,
                    int(len(self.gap_cells)), self.gap_cells.ctypes.data, self.gap_ptr.ctypes.data,
                    self.gap_post.ctypes.data, self.gap_coef.ctypes.data, self.gap_current.ctypes.data,
                    self.slow_flag.ctypes.data, self.slow_fraction, self.tau_slow_ms, self.g2.ctypes.data, self.v_floor,
                    self.slow_conductance, self.slow_conductance_max,
                    None if self.presyn_edge is None else self.presyn_edge.ctypes.data,
                    None if self.ln_cell is None else self.ln_cell.ctypes.data, self.ln_trace.ctypes.data,
                    self.presyn["tau_rise_ms"], self.presyn["tau_decay_ms"], self.presyn["f_min"],
                    self.presyn["l_half_hz"] if self.presyn_edge is not None else 0.0, self.presyn["ln_count"],
                    int(len(self.graded_cells)), self.graded_cells.ctypes.data if len(self.graded_cells) else None,
                    self.graded_flag.ctypes.data if len(self.graded_cells) else None, self.graded_rate)
        wall = time.perf_counter() - started
        brain.cursor = int(clock[0])
        brain.total_spikes += int(brain.counts.sum(dtype=np.int64))
        brain.sim_ms += steps * brain.dt
        return brain.counts.copy(), wall
