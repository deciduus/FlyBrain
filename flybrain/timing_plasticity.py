"""Measured KC-to-MBON timing kernel (Handler et al. 2019), declared in
docs/research/2026-09-13-timing-rule-spec.md.

Subclasses the candidate rule so that edge validation, weight tracking and
state persistence are shared; only the update differs. Spike histories are
transient (cleared at test time) and are not persisted.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from flybrain.conditioning import CandidateEligibilityPlasticity

# Handler 2019 Fig. 2E, ISI = DAN onset - KC onset (s) -> change in gamma-4 MBON response (dF/F, graphical).
HANDLER_ISI_S = np.array([-6.0, -1.2, -0.6, 0.0, 0.5, 6.0])
HANDLER_CHANGE = np.array([0.15, 1.55, 0.05, -0.85, -0.65, -0.10])
KERNEL_WINDOW_MS = 6000.0
ETA_PER_PAIR = math.log(2.0) / 300.0  # halving at ISI 0 over an assumed 300 spike pairs
FRACTION_CEILING = 2.0


def timing_kernel(isi_ms: np.ndarray) -> np.ndarray:
    """K(ISI): piecewise-linear interpolation of the measured curve, K(0) = -1, zero outside +/-6 s."""
    isi_s = np.asarray(isi_ms, dtype=np.float64) / 1000.0
    values = np.interp(isi_s, HANDLER_ISI_S, HANDLER_CHANGE / 0.85)
    return np.where(np.abs(isi_s) <= 6.0, values, 0.0)


class MeasuredTimingPlasticity(CandidateEligibilityPlasticity):
    """Every (KC spike, teacher spike) pair within 6 s scales the edge by exp(eta * K(t_teacher - t_kc))."""

    def __init__(self, brain: Any, eligible_edge_indices: np.ndarray, pre_kc_indices: np.ndarray, teacher_index: int,
                 *, eta: float = ETA_PER_PAIR, minimum_fraction: float = 0.1, enabled: bool = True,
                 bin_ms: float = 5.0, teacher_tonic_hz: float = 0.0) -> None:
        super().__init__(brain, eligible_edge_indices, pre_kc_indices, teacher_index,
                         eta=eta, minimum_fraction=minimum_fraction, enabled=enabled)
        if bin_ms <= 0 or KERNEL_WINDOW_MS % bin_ms:
            raise ValueError("bin_ms must divide the 6 s kernel window")
        self.bin_ms = float(bin_ms)
        if not math.isfinite(teacher_tonic_hz) or teacher_tonic_hz < 0 or teacher_tonic_hz > 200:
            raise ValueError("teacher_tonic_hz must lie in [0, 200]")
        # Declared tonic (resting) teacher rate. The measured kernel (Handler 2019) was obtained with
        # DAN pulses on top of the cell's own tonic firing, so the rule pairs KC spikes with the teacher's
        # deviation from that rate: observed count minus the expected tonic count per bin. Zero keeps
        # the original every-spike pairing.
        self.teacher_tonic_hz = float(teacher_tonic_hz)
        self.teacher_tonic_per_bin = self.teacher_tonic_hz * self.bin_ms / 1000.0
        self.window_bins = int(KERNEL_WINDOW_MS / bin_ms)
        # Ring buffers of spike counts for the last 6 s: KC per edge, teacher scalar.
        self.kc_history = np.zeros((self.window_bins, len(self.eligible_edge_indices)), dtype=np.int32)
        self.teacher_history = np.zeros(self.window_bins, dtype=np.float64)  # tonic-subtracted counts
        self.cursor = 0
        # Kernel sampled at lags of whole bins: K(+lag) for teacher after KC, K(-lag) for teacher before KC.
        lags_ms = np.arange(self.window_bins) * self.bin_ms
        self.kernel_teacher_after = timing_kernel(lags_ms)
        self.kernel_teacher_before = timing_kernel(-lags_ms)
        self.pairs_seen = 0

    def clear_history(self) -> None:
        self.kc_history.fill(0)
        self.teacher_history.fill(0)
        self.cursor = 0

    def update(self, spike_counts: np.ndarray, duration_ms: float) -> dict[str, Any]:
        if not isinstance(spike_counts, np.ndarray) or spike_counts.shape != (int(self.brain.n),):
            raise ValueError("spike_counts must be an integer array with one entry per neuron")
        if not math.isclose(float(duration_ms), self.bin_ms, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("this rule expects one update per bin of bin_ms")
        if np.any(spike_counts < 0):
            raise ValueError("spike_counts must be nonnegative")
        self._require_tracked_weights()
        kc_now = np.asarray(spike_counts[self.pre_kc_indices], dtype=np.float64)
        teacher_now = int(spike_counts[self.teacher_index])
        teacher_signal = float(teacher_now) - self.teacher_tonic_per_bin
        # Lag index j counts bins back from now: history row (cursor - j) mod window.
        order = (self.cursor - np.arange(self.window_bins)) % self.window_bins
        exponent = np.zeros(len(self.eligible_edge_indices), dtype=np.float64)
        pairs = 0
        if teacher_signal != 0.0:
            past_kc = self.kc_history[order]                       # rows: lag j = 0..W-1 (lag 0 = this bin, not yet stored)
            weights = self.kernel_teacher_after[1:]                # lag >= 1 bin: teacher after KC
            exponent += teacher_signal * (weights[:, None] * past_kc[1:]).sum(axis=0)
            exponent += teacher_signal * self.kernel_teacher_after[0] * kc_now   # same bin: ISI 0
            pairs += int(teacher_now * (past_kc[1:].sum() + kc_now.sum()))
        if kc_now.any():
            past_teacher = self.teacher_history[order]
            weights = self.kernel_teacher_before[1:]               # lag >= 1 bin: teacher before KC
            exponent += kc_now * float((weights * past_teacher[1:]).sum())
            pairs += int(kc_now.sum() * np.rint(past_teacher[1:] + self.teacher_tonic_per_bin).sum())
        next_weights = self.current_weights.copy()
        if self.enabled and np.any(exponent != 0.0):
            fraction = np.asarray(next_weights / self.base_weights, dtype=np.float64) * np.exp(np.clip(self.eta * exponent, -700.0, 700.0))
            fraction = np.clip(fraction, self.minimum_fraction, FRACTION_CEILING)
            next_weights = np.asarray(self.base_weights * fraction, dtype=np.float32)
            if not np.isfinite(next_weights).all():
                raise ValueError("plastic weight update would become nonfinite")
        # Store this bin, then advance.
        self.kc_history[self.cursor] = spike_counts[self.pre_kc_indices]
        self.teacher_history[self.cursor] = teacher_signal
        self.cursor = (self.cursor + 1) % self.window_bins
        if self.enabled and np.any(exponent != 0.0):
            self.brain.weight[self.eligible_edge_indices] = next_weights
        self.current_weights[:] = next_weights
        self.elapsed_ms += self.bin_ms
        self.update_count += 1
        self.teacher_spikes_observed += teacher_now
        self.pairs_seen += pairs
        return {"enabled": self.enabled, "teacher_spikes": teacher_now, "pairs": pairs,
                "changed_edge_count": int(np.count_nonzero(self.current_weights != self.base_weights)),
                "min_fraction": float(np.min(self.current_weights / self.base_weights)),
                "max_fraction": float(np.max(self.current_weights / self.base_weights))}


def restore_weights(brain: Any, path: str) -> dict[str, Any]:
    """Apply saved plastic weights (which may exceed base, unlike the candidate rule) to a fresh brain.

    Validates edge identity and base weights before any mutation; learning stays off.
    """
    with np.load(path, allow_pickle=False) as saved:
        edges = np.asarray(saved["eligible_edge_indices"], dtype=np.int64)
        base = np.asarray(saved["base_weights"], dtype=np.float32)
        current = np.asarray(saved["current_weights"], dtype=np.float32)
    if edges.ndim != 1 or base.shape != edges.shape or current.shape != edges.shape:
        raise ValueError("saved plastic arrays are misaligned")
    if not np.array_equal(np.asarray(brain.weight[edges], dtype=np.float32), base):
        raise ValueError("saved base weights do not match the destination graph")
    fractions = current / base
    if not np.isfinite(fractions).all() or np.any(fractions < 0.1 - 1e-6) or np.any(fractions > FRACTION_CEILING + 1e-6):
        raise ValueError("saved weights violate the declared fraction bounds")
    brain.weight[edges] = current
    return {"edges": int(len(edges)), "changed": int(np.count_nonzero(current != base)),
            "min_fraction": float(fractions.min()), "max_fraction": float(fractions.max())}
