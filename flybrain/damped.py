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
                                                  ctypes.c_void_p, ctypes.c_float, ctypes.c_float,
                                                  ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                                  ctypes.c_void_p, ctypes.c_void_p])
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
        self.kernel = load_kernel()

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
                "gap_coupled_cells": int(len(self.gap_cells)), "gap_edges": int(len(self.gap_post))}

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
                    int(len(self.gap_cells)), self.gap_cells.ctypes.data, self.gap_ptr.ctypes.data,
                    self.gap_post.ctypes.data, self.gap_coef.ctypes.data, self.gap_current.ctypes.data)
        wall = time.perf_counter() - started
        brain.cursor = int(clock[0])
        brain.total_spikes += int(brain.counts.sum(dtype=np.int64))
        brain.sim_ms += steps * brain.dt
        return brain.counts.copy(), wall
