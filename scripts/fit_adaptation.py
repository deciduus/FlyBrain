"""Fit the stage-2 adaptation increment b to Seki et al. 2010 single-cell measurements.

Seki, Rybak, Wicher, Sachse, Hansson 2010, J Neurophysiol 104:1007-1019,
doi:10.1152/jn.00087.2010, Table 1: "spike adaptation" is the number of spikes
in the first 500 ms after the first spike divided by the number in the first
1,000 ms, under constant current, at the first trace with more than five spikes
in that second. 50 percent means no adaptation, 100 percent means firing stops.

This script integrates ONE isolated model cell with the exact kernel equations
(0.1 ms steps, 20 ms membrane, -52 rest, -45 threshold, 2.2 ms refractory,
adaptation current a += b at each spike, decaying with tau_a, subtracting from
drive) and solves for b by bisection so the cell reproduces a target ratio.
The constant current is fixed so that the unadapted cell fires at a declared
initial rate inside the paper's plotted range (Fig. 2 axes reach 40 to 60 Hz;
default 30 Hz). The ratio is then monotonic in b and the bisection is well
posed. No network output is used. Run with any Python that has numpy.
"""
from __future__ import annotations

import argparse
import json
import math

import numpy as np

DT, TAU_M, REST, THRESHOLD, REFRACTORY_MS = 0.1, 20.0, -52.0, -45.0, 2.2


def spike_times(current: float, b: float, tau_a: float, duration_ms: float = 1200.0) -> list[float]:
    v, a, refractory, t = REST, 0.0, 0, 0.0
    steps = int(round(duration_ms / DT))
    ev, ea = math.exp(-DT / TAU_M), math.exp(-DT / tau_a)
    times = []
    for _ in range(steps):
        t += DT
        if refractory > 0:
            refractory -= 1
            continue
        # Exact per-step update of dv/dt = (-(v-rest) + I - a)/tau_m with a held over the step.
        v = REST + (v - REST) * ev + (current - a) * (1.0 - ev)
        a *= ea
        if v > THRESHOLD:
            times.append(t)
            v = REST
            a += b
            refractory = int(round(REFRACTORY_MS / DT))
    return times


def adaptation_ratio(times: list[float]) -> float | None:
    if not times:
        return None
    first = times[0]
    n1000 = sum(1 for x in times if x - first < 1000.0)
    n500 = sum(1 for x in times if x - first < 500.0)
    return n500 / n1000 if n1000 > 5 else None


def current_for_rate(rate_hz: float) -> float:
    """Constant current at which the unadapted cell fires at rate_hz (isolated-cell formula)."""
    interval = 1000.0 / rate_hz - REFRACTORY_MS
    ratio = math.exp(interval / TAU_M)
    return (THRESHOLD - REST) * ratio / (ratio - 1.0)


def fit_b(target: float, tau_a: float, initial_rate_hz: float = 30.0) -> dict:
    current = current_for_rate(initial_rate_hz)
    lo, hi = 0.0, 20.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        ratio = adaptation_ratio(spike_times(current, mid, tau_a))
        if ratio is not None and ratio < target:
            lo = mid
        else:
            hi = mid  # too much adaptation, or firing stopped before six spikes
    b = 0.5 * (lo + hi)
    times = spike_times(current, b, tau_a)
    return {"tau_adapt_ms": tau_a, "adapt_b": b, "target_ratio": target, "achieved_ratio": adaptation_ratio(times),
            "measurement_current": current, "spikes_first_second": sum(1 for x in times if x - times[0] < 1000.0),
            "initial_rate_hz": 1000.0 / (times[1] - times[0]) if len(times) > 1 else None,
            "rate_last_200ms_hz": 5.0 * sum(1 for x in times if 800.0 <= x - times[0] < 1000.0)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=float, nargs="+", default=[0.782, 0.605],
                        help="n-weighted mean of Seki Table 1 (0.782) and the least adapting class (0.605)")
    parser.add_argument("--tau", type=float, nargs="+", default=[500.0, 200.0, 1000.0])
    parser.add_argument("--initial-rate", type=float, default=30.0,
                        help="unadapted firing rate the constant current is set to (Hz)")
    args = parser.parse_args()
    results = [fit_b(target, tau, args.initial_rate) for target in args.targets for tau in args.tau]
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
