"""Visual door: per-receptor luminance to R1-R6 drive current, measured dynamics.

Declared in docs/research/2026-09-13-photoreceptor-spec.md and
benchmarks/photoreceptor.json before this module ran. An adapting background
estimate, a log-contrast signal, a log-normal impulse response whose gain,
time-to-peak and width depend on the background (Juusola and Hardie 2001,
doi:10.1085/jgp.117.1.3, in vivo R1-R6 at 25 C), a measured steady-state
depolarization per background, and a declared conversion of millivolts to the
retained proxy's current units.  R1-R6 are graded cells in the fly and uniform
spiking LIF units in this proxy; that coarse approximation is inherited from
the pinned source and declared here, not measured.  The lamina stage is
unresolved and the source's 12-unit lamina bias is not produced by this
module; callers add it explicitly.  No learning rule, decoder, reward, action
or body takes part.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np


MODEL = "juusola_hardie_2001_lognormal_adapting_v1"
SCHEMA = "flybrain.photoreceptor.v1"
SOURCE = "Juusola and Hardie 2001, J Gen Physiol 117:3-25, doi:10.1085/jgp.117.1.3"
LAMINA_STATUS = ("unresolved; source lamina bias retained by the caller; Zheng et al. 2006 "
                 "doi:10.1085/jgp.200509470 gives a graded phasic LMC hyperpolarization but no "
                 "spiking-proxy current rule")

# Adapting backgrounds of the source, log10(I / I0); BG0 is renderer luminance 1.0 (declared).
BACKGROUND_LOG10 = np.array([-4.0, -3.0, -2.0, -1.0, 0.0])
# Fig. 6A mid-band contrast gain, mV per unit contrast (graphical).
CONTRAST_GAIN_MV = np.array([3.0, 10.0, 15.0, 17.0, 18.0])
# Fig. 6H filled squares, ms (graphical; text: about 40 ms at BG-4 to about 20 ms at BG0).
TIME_TO_PEAK_MS = np.array([33.0, 27.0, 24.0, 23.0, 21.0])
# Fig. 7A log-normal width factor (graphical at BG-4 and BG0; intermediates interpolated).
LOGNORMAL_WIDTH = np.array([0.42, 0.38, 0.35, 0.32, 0.29])
# Fig. 6D dead time, ms (graphical; recorded only, the log-normal fit absorbs it).
DEAD_TIME_MS = np.array([22.0, 17.0, 13.0, 11.0, 10.0])
# Fig. 4E mean depolarization above dark rest, mV (graphical; legend: +28 mV BG-4 to BG0).
STEADY_DEPOLARIZATION_MV = np.array([2.0, 9.0, 19.0, 25.0, 30.0])
# Fig. 6A BG0 low-frequency roll-off: about 20 mV at 3 Hz, about 8 mV at 0.5 Hz (graphical).
BACKGROUND_TAU_MS = 150.0
# BG-4 luminance in renderer units: the floor of the measured range (declared mapping).
LUMINANCE_FLOOR = 1e-4
# Dark-adapted saturating impulse responses reach about 75 mV (Results, Fig. 3A).
VOLTAGE_MAX_MV = 75.0
# Declared conversion: source asymptotic drive 30 units == measured BG0 steady state 30 mV.
SOURCE_ASYMPTOTIC_DRIVE = 30.0
CURRENT_PER_MV = SOURCE_ASYMPTOTIC_DRIVE / STEADY_DEPOLARIZATION_MV[-1]
KERNEL_SUBSTEP_MS = 1.0
KERNEL_LENGTH_MS = 150.0
STEP_MS = 5.0

# The pinned source encoder (doom/engine.py step): 10 ms discrete low-pass, 30 L / (0.02 + L).
SOURCE_LOWPASS_TAU_MS = 10.0
SOURCE_HALF_SATURATION = 0.02


def _finite(value: Any, name: str, *, low: float = -math.inf, high: float = math.inf) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, float, np.integer, np.floating)):
        raise ValueError(f"{name} must be a finite number")
    result = float(value)
    if not math.isfinite(result) or result < low or result > high:
        raise ValueError(f"{name} must be finite and between {low} and {high}")
    return result


def _luminance(value: Any, cell_count: int) -> np.ndarray:
    lum = np.asarray(value, dtype=np.float64)
    if lum.shape != (cell_count,) or not np.isfinite(lum).all() or np.any(lum < 0) or np.any(lum > 1):
        raise ValueError("luminance must be a finite vector in [0, 1] with one entry per cell")
    return lum


def background_parameters(background: np.ndarray) -> dict[str, np.ndarray]:
    """Gain, time-to-peak, width and steady depolarization at each cell's background.

    Linear interpolation in log10(B + floor) between the five measured
    backgrounds; constant outside them (numpy.interp clamps).
    """

    b = np.asarray(background, dtype=np.float64)
    if not np.isfinite(b).all() or np.any(b < 0):
        raise ValueError("background must be finite and nonnegative")
    x = np.log10(b + LUMINANCE_FLOOR)
    return {
        "log10": x,
        "gain_mv": np.interp(x, BACKGROUND_LOG10, CONTRAST_GAIN_MV),
        "time_to_peak_ms": np.interp(x, BACKGROUND_LOG10, TIME_TO_PEAK_MS),
        "width": np.interp(x, BACKGROUND_LOG10, LOGNORMAL_WIDTH),
        "dead_time_ms": np.interp(x, BACKGROUND_LOG10, DEAD_TIME_MS),
        "steady_mv": np.interp(x, BACKGROUND_LOG10, STEADY_DEPOLARIZATION_MV),
    }


def lognormal_kernel(time_to_peak_ms: np.ndarray, width: np.ndarray, taps_ms: np.ndarray) -> np.ndarray:
    """Unit-area log-normal impulse response per cell, one row per cell, one column per tap.

    k(t) = exp(-(ln(t / tp))^2 / (2 sigma^2)) (Juusola and Hardie 2001, Fig. 7A),
    normalized so that the sum over taps times the tap spacing is 1.
    """

    tp = np.atleast_1d(np.asarray(time_to_peak_ms, dtype=np.float64))[:, None]
    sigma = np.atleast_1d(np.asarray(width, dtype=np.float64))[:, None]
    t = np.asarray(taps_ms, dtype=np.float64)[None, :]
    if t.shape[1] < 2 or np.any(t <= 0) or np.any(np.diff(t[0]) <= 0):
        raise ValueError("taps_ms must be increasing positive times")
    if np.any(tp <= 0) or np.any(sigma <= 0):
        raise ValueError("time_to_peak_ms and width must be positive")
    kernel = np.exp(-np.log(t / tp) ** 2 / (2.0 * sigma ** 2))
    spacing = float(t[0, 1] - t[0, 0])
    area = kernel.sum(axis=1, keepdims=True) * spacing
    return kernel / area


def current_for_depolarization(depolarization_mv: np.ndarray) -> np.ndarray:
    """Declared conversion: one proxy current unit per millivolt, clipped at zero."""

    v = np.asarray(depolarization_mv, dtype=np.float64)
    if not np.isfinite(v).all():
        raise ValueError("depolarization must be finite")
    return np.clip(v, 0.0, None) * CURRENT_PER_MV


class PhotoreceptorTransduction:
    """Per-cell adapting background, contrast history and depolarization.

    Luminance in [0, 1] per cell per bin; bin-mean depolarization in mV out.
    Every constant is a text value or a graphical estimate named in the module
    header; the luminance-to-background mapping and the mV-to-current rule are
    declared in the spec.
    """

    def __init__(self, cell_count: int, *, step_ms: float = STEP_MS, initial_luminance: float = 0.0) -> None:
        if isinstance(cell_count, bool) or not isinstance(cell_count, (int, np.integer)) or cell_count <= 0:
            raise ValueError("cell_count must be a positive integer")
        step = _finite(step_ms, "step_ms", low=KERNEL_SUBSTEP_MS, high=1000.0)
        substeps = int(round(step / KERNEL_SUBSTEP_MS))
        if not math.isclose(substeps * KERNEL_SUBSTEP_MS, step, rel_tol=0.0, abs_tol=1e-9):
            raise ValueError("step_ms must be a multiple of the 1 ms kernel substep")
        start = _finite(initial_luminance, "initial_luminance", low=0.0, high=1.0)
        self.cell_count = int(cell_count)
        self.step_ms = step
        self.substeps = substeps
        self.taps = int(round(KERNEL_LENGTH_MS / KERNEL_SUBSTEP_MS))
        self.taps_ms = (np.arange(self.taps) + 1.0) * KERNEL_SUBSTEP_MS
        # State: background estimate, contrast history (newest first) and last voltage.
        self.background = np.full(self.cell_count, start, dtype=np.float64)
        self.history = np.zeros((self.cell_count, self.taps), dtype=np.float64)
        self.depolarization = np.interp(np.log10(start + LUMINANCE_FLOOR), BACKGROUND_LOG10,
                                        STEADY_DEPOLARIZATION_MV) * np.ones(self.cell_count)
        self.elapsed_ms = 0.0
        self._decay = math.exp(-KERNEL_SUBSTEP_MS / BACKGROUND_TAU_MS)

    def step(self, luminance: np.ndarray) -> np.ndarray:
        """Advance one bin at constant luminance; return the bin-mean depolarization in mV."""

        lum = _luminance(luminance, self.cell_count)
        params = background_parameters(self.background)
        kernel = lognormal_kernel(params["time_to_peak_ms"], params["width"], self.taps_ms)
        gain = params["gain_mv"]
        total = np.zeros(self.cell_count, dtype=np.float64)
        background = self.background
        history = self.history
        for _ in range(self.substeps):
            contrast = np.log((lum + LUMINANCE_FLOOR) / (background + LUMINANCE_FLOOR))
            history = np.roll(history, 1, axis=1)
            history[:, 0] = contrast
            background = lum + (background - lum) * self._decay
            steady = np.interp(np.log10(background + LUMINANCE_FLOOR), BACKGROUND_LOG10, STEADY_DEPOLARIZATION_MV)
            transient = gain * (kernel * history).sum(axis=1) * KERNEL_SUBSTEP_MS
            total += np.clip(steady + transient, 0.0, VOLTAGE_MAX_MV)
        if not np.isfinite(total).all():
            raise ValueError("transduction state would become nonfinite")
        self.background = background
        self.history = history
        self.depolarization = total / self.substeps
        self.elapsed_ms += self.step_ms
        return self.depolarization.copy()

    def current(self, luminance: np.ndarray) -> np.ndarray:
        """Step and convert to proxy current units (float64; caller casts and places)."""

        return current_for_depolarization(self.step(luminance))

    def state(self) -> dict[str, Any]:
        return {
            "model": MODEL, "source": SOURCE, "cell_count": self.cell_count, "step_ms": self.step_ms,
            "elapsed_ms": self.elapsed_ms, "lamina": LAMINA_STATUS,
            "constants": {
                "background_log10": BACKGROUND_LOG10.tolist(), "contrast_gain_mv": CONTRAST_GAIN_MV.tolist(),
                "time_to_peak_ms": TIME_TO_PEAK_MS.tolist(), "lognormal_width": LOGNORMAL_WIDTH.tolist(),
                "dead_time_ms_recorded_only": DEAD_TIME_MS.tolist(),
                "steady_depolarization_mv": STEADY_DEPOLARIZATION_MV.tolist(),
                "background_tau_ms": BACKGROUND_TAU_MS, "luminance_floor": LUMINANCE_FLOOR,
                "voltage_max_mv": VOLTAGE_MAX_MV, "current_per_mv": CURRENT_PER_MV,
                "kernel_substep_ms": KERNEL_SUBSTEP_MS, "kernel_length_ms": KERNEL_LENGTH_MS,
            },
            "mean_background": float(self.background.mean()),
            "mean_depolarization_mv": float(self.depolarization.mean()),
        }


class SourceEncoderDrive:
    """The pinned source's retinal encoder, reproduced for comparison only.

    doom/engine.py step: ``alpha = 1 - exp(-duration / 10 ms)``, low-pass of the
    clipped luminance updated once per bin, then ``30 L / (0.02 + L)``.  The
    source labels this as not a calibrated phototransduction model.
    """

    def __init__(self, cell_count: int, *, step_ms: float = STEP_MS) -> None:
        if isinstance(cell_count, bool) or not isinstance(cell_count, (int, np.integer)) or cell_count <= 0:
            raise ValueError("cell_count must be a positive integer")
        self.cell_count = int(cell_count)
        self.step_ms = _finite(step_ms, "step_ms", low=0.1, high=1000.0)
        self.filtered = np.zeros(self.cell_count, dtype=np.float32)
        self.alpha = 1.0 - math.exp(-self.step_ms / SOURCE_LOWPASS_TAU_MS)

    def current(self, luminance: np.ndarray) -> np.ndarray:
        lum = _luminance(luminance, self.cell_count)
        self.filtered += np.float32(self.alpha) * (np.clip(lum, 0, 1).astype(np.float32) - self.filtered)
        return (SOURCE_ASYMPTOTIC_DRIVE * self.filtered / (SOURCE_HALF_SATURATION + self.filtered)).astype(np.float64)


# ---------------------------------------------------------------------------
# Luminance patterns on the inferred rays (declared in benchmarks/photoreceptor.json)
# ---------------------------------------------------------------------------

def ray_azimuth_deg(rays: np.ndarray) -> np.ndarray:
    """Azimuth of each unit ray in degrees, body +X forward, +Y left; positive is left."""

    r = np.asarray(rays, dtype=np.float64)
    if r.ndim != 2 or r.shape[1] != 3 or not np.isfinite(r).all():
        raise ValueError("rays must be finite XYZ rows")
    return np.degrees(np.arctan2(r[:, 1], r[:, 0]))


def pattern_luminance(stimulus: dict[str, Any], azimuth_deg: np.ndarray, time_in_stimulus_ms: float,
                      stimulus_ms: float, *, background: float = 0.0, intensity: float = 1.0) -> np.ndarray:
    """Luminance per receptor at one time inside the stimulus window.

    ``whole_field_step``: every receptor at ``intensity``.  ``whole_field_square_wave``:
    every receptor alternates intensity/background at ``frequency_hz`` starting ON.
    ``azimuth_bar``: receptors whose azimuth lies within ``bar_width_deg`` behind a
    leading edge that moves linearly from ``start_deg`` to ``end_deg`` over the
    stimulus are at ``intensity``.  Outside [0, stimulus_ms) everything is background.
    """

    az = np.asarray(azimuth_deg, dtype=np.float64)
    if az.ndim != 1 or not np.isfinite(az).all():
        raise ValueError("azimuth_deg must be a finite vector")
    t = _finite(time_in_stimulus_ms, "time_in_stimulus_ms")
    duration = _finite(stimulus_ms, "stimulus_ms", low=1e-9)
    low = _finite(background, "background", low=0.0, high=1.0)
    high = _finite(intensity, "intensity", low=0.0, high=1.0)
    lum = np.full(az.shape, low, dtype=np.float64)
    if not 0.0 <= t < duration:
        return lum
    kind = stimulus.get("kind")
    if kind == "whole_field_step":
        lum[:] = high
    elif kind == "whole_field_square_wave":
        frequency = _finite(stimulus.get("frequency_hz"), "frequency_hz", low=1e-9)
        phase = (t / 1000.0) * frequency
        if phase - math.floor(phase) < 0.5:
            lum[:] = high
    elif kind == "azimuth_bar":
        width = _finite(stimulus.get("bar_width_deg"), "bar_width_deg", low=1e-9, high=360.0)
        start = _finite(stimulus.get("start_deg"), "start_deg")
        end = _finite(stimulus.get("end_deg"), "end_deg")
        leading = start + (end - start) * (t / duration)
        offset = (leading - az + 180.0) % 360.0 - 180.0
        lum[(offset >= 0.0) & (offset < width)] = high
    else:
        raise ValueError(f"unknown stimulus kind {kind!r}")
    return lum
