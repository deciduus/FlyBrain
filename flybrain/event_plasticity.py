"""Measured event rule for KC-to-MBON plasticity (rule 3), declared in
docs/research/2026-09-13-timing-rule-spec.md (section "Rule 3").

What the measurements support (docs/research/2026-09-14-dan-dose-plasticity.md):
  - the Handler 2019 kernel was measured per pairing of an odor with a DAN
    activation burst (five 100 ms pulses), not per DAN spike;
  - tonic PPL1 firing (about 20 spikes/s in vivo) does not potentiate naive
    synapses; its only measured plastic effect is a slow relaxation toward
    baseline over tens of minutes, which is outside this protocol and omitted;
  - depression saturates at the smallest dose tested.

Rule: the teacher signal is an EVENT, a 100 ms window in which the teacher's
spike count exceeds a threshold measured from the same brain's resting windows.
Events are non-overlapping. For every eligible edge:
  - forward (KC before DAN): at an event, if the KC spiked within the last 6 s,
    the weight is multiplied once by (1 + change(lag))^(1/5), lag = event time
    minus the most recent KC spike time;
  - backward (DAN before KC): at a KC spike, if a teacher event occurred within
    the last 6 s and this edge has not yet been credited for that event, the
    weight is multiplied once by (1 + change(-lag))^(1/5).
Five events at a given ISI therefore reproduce Handler's measured fractional
change at that ISI (one pairing = five pulses). Weight fractions are clamped to
[minimum_fraction, FRACTION_CEILING] as in rule 2; the floor stands in for the
measured saturation of depression. Spike histories are transient.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from flybrain.conditioning import CandidateEligibilityPlasticity
from flybrain.timing_plasticity import FRACTION_CEILING, HANDLER_CHANGE, HANDLER_ISI_S, KERNEL_WINDOW_MS

PULSES_PER_PAIRING = 5  # Handler 2019: five 100 ms DAN pulses per pairing
EVENT_WINDOW_MS = 100.0  # Handler 2019 pulse length


def measured_change(isi_ms: np.ndarray) -> np.ndarray:
    """Fractional change of the MBON response after one full pairing at this ISI (Handler 2019 Fig. 2E,
    graphical), piecewise-linear, zero outside +/-6 s. ISI = DAN time - KC time."""
    isi_s = np.asarray(isi_ms, dtype=np.float64) / 1000.0
    values = np.interp(isi_s, HANDLER_ISI_S, HANDLER_CHANGE)
    return np.where(np.abs(isi_s) <= 6.0, values, 0.0)


class MeasuredEventPlasticity(CandidateEligibilityPlasticity):
    """Rule 3: per (KC, teacher event) pairing, multiplicative, saturating by clamp."""

    def __init__(self, brain: Any, eligible_edge_indices: np.ndarray, pre_kc_indices: np.ndarray, teacher_index: int,
                 *, event_threshold: float, minimum_fraction: float = 0.1, enabled: bool = True, bin_ms: float = 5.0) -> None:
        super().__init__(brain, eligible_edge_indices, pre_kc_indices, teacher_index,
                         eta=1.0, minimum_fraction=minimum_fraction, enabled=enabled)
        if bin_ms <= 0 or KERNEL_WINDOW_MS % bin_ms or EVENT_WINDOW_MS % bin_ms:
            raise ValueError("bin_ms must divide the 6 s kernel window and the 100 ms event window")
        if not math.isfinite(event_threshold) or event_threshold < 0:
            raise ValueError("event_threshold must be a nonnegative spike count per 100 ms window")
        self.bin_ms = float(bin_ms)
        self.event_threshold = float(event_threshold)
        self.window_bins = int(KERNEL_WINDOW_MS / bin_ms)
        self.event_bins = int(EVENT_WINDOW_MS / bin_ms)
        n_edges = len(self.eligible_edge_indices)
        self.last_kc_bin = np.full(n_edges, -10**9, dtype=np.int64)     # absolute bin of each KC's most recent spike
        self.teacher_recent = np.zeros(self.event_bins, dtype=np.int32)  # trailing 100 ms of teacher counts
        self.cursor = 0
        self.bin_index = 0
        self.last_event_bin = -10**9
        self.event_id = 0
        self.credited_event = np.zeros(n_edges, dtype=np.int64)          # last event id credited backward per edge
        lags = np.arange(self.window_bins + 1) * self.bin_ms
        self.per_event_log_forward = np.log1p(measured_change(lags)) / PULSES_PER_PAIRING     # DAN after KC by lag
        self.per_event_log_backward = np.log1p(measured_change(-lags)) / PULSES_PER_PAIRING   # DAN before KC by lag
        self.events_seen = 0
        self.pairings_seen = 0

    def clear_history(self) -> None:
        self.last_kc_bin.fill(-10**9)
        self.teacher_recent.fill(0)
        self.cursor = 0
        self.last_event_bin = -10**9
        self.credited_event.fill(0)

    def update(self, spike_counts: np.ndarray, duration_ms: float) -> dict[str, Any]:
        if not isinstance(spike_counts, np.ndarray) or spike_counts.shape != (int(self.brain.n),):
            raise ValueError("spike_counts must be an integer array with one entry per neuron")
        if not math.isclose(float(duration_ms), self.bin_ms, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("this rule expects one update per bin of bin_ms")
        if np.any(spike_counts < 0):
            raise ValueError("spike_counts must be nonnegative")
        self._require_tracked_weights()
        kc_now = np.asarray(spike_counts[self.pre_kc_indices]) > 0
        teacher_now = int(spike_counts[self.teacher_index])
        self.teacher_recent[self.cursor] = teacher_now
        self.cursor = (self.cursor + 1) % self.event_bins
        window_count = int(self.teacher_recent.sum())
        log_change = np.zeros(len(self.eligible_edge_indices), dtype=np.float64)
        pairings = 0
        # Teacher event: trailing 100 ms above threshold, no overlap with the previous event.
        is_event = window_count > self.event_threshold and (self.bin_index - self.last_event_bin) >= self.event_bins
        if is_event:
            self.event_id += 1
            self.last_event_bin = self.bin_index
            self.events_seen += 1
            lag = self.bin_index - self.last_kc_bin            # bins since each KC's last spike (this bin counts as lag 0)
            lag = np.where(kc_now, 0, lag)
            hit = lag <= self.window_bins
            log_change[hit] += self.per_event_log_forward[lag[hit]]
            self.credited_event[hit & kc_now] = self.event_id  # a KC spiking in the event bin is the ISI-0 case, not backward
            pairings += int(hit.sum())
        # Backward: KC spike after a teacher event within 6 s, credited once per (edge, event).
        if kc_now.any() and self.event_id > 0:
            lag_event = self.bin_index - self.last_event_bin
            if 0 < lag_event <= self.window_bins:
                eligible = kc_now & (self.credited_event < self.event_id)
                log_change[eligible] += self.per_event_log_backward[lag_event]
                self.credited_event[eligible] = self.event_id
                pairings += int(eligible.sum())
        next_weights = self.current_weights.copy()
        if self.enabled and np.any(log_change != 0.0):
            fraction = np.asarray(next_weights / self.base_weights, dtype=np.float64) * np.exp(log_change)
            fraction = np.clip(fraction, self.minimum_fraction, FRACTION_CEILING)
            next_weights = np.asarray(self.base_weights * fraction, dtype=np.float32)
            if not np.isfinite(next_weights).all():
                raise ValueError("plastic weight update would become nonfinite")
        self.last_kc_bin[kc_now] = self.bin_index
        self.bin_index += 1
        if self.enabled and np.any(log_change != 0.0):
            self.brain.weight[self.eligible_edge_indices] = next_weights
        self.current_weights[:] = next_weights
        self.elapsed_ms += self.bin_ms
        self.update_count += 1
        self.teacher_spikes_observed += teacher_now
        self.pairings_seen += pairings
        return {"enabled": self.enabled, "teacher_spikes": teacher_now, "event": bool(is_event), "pairings": pairings,
                "changed_edge_count": int(np.count_nonzero(self.current_weights != self.base_weights)),
                "min_fraction": float(np.min(self.current_weights / self.base_weights)),
                "max_fraction": float(np.max(self.current_weights / self.base_weights))}
