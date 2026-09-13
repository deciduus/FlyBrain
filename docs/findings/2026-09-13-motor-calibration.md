# Independent body motor-direction calibration

The current FlyGym body has a clear, deterministic side-to-yaw mapping. With the
initial heading along world +X, stronger **left-leg** CPG amplitude turns the
body toward world -Y (negative yaw), while stronger **right-leg** amplitude
turns it toward world +Y (positive yaw).

This identifies a concrete boundary issue for the neural orientation work. The
current neural decoder's positive `turn` value produces
`[forward * (1 + turn), forward * (1 - turn)]` after scaling, so positive turn
makes the left side stronger and therefore produces **negative physical yaw**.
Whether the neural signal itself should be positive for a left or right cue
still needs the separate neural calibration. This result diagnoses the motor
sign only; it does not justify changing a gain or relabeling the prior target.

## Predeclared protocol

The plan is [motor-calibration.json](../../benchmarks/motor-calibration.json).
It declared four open-loop commands before execution: zero `[0, 0]`, straight
`[1, 1]`, left side stronger `[1, 0.5]`, and right side stronger `[0.5, 1]`.
Index 0 sets the amplitudes of `lf/lm/lh`; index 1 sets `rf/rm/rh`.

Each command ran twice from a fresh FlyGym body and a controller reset with seed
0. Each trial lasted 3.0 simulated seconds at the unchanged 0.1 ms physics and
controller timestep. Physical state was sampled every 20 ms. The transient
window was 0.00-0.75 s and the settled window was 2.00-3.00 s. A settled yaw
rate whose magnitude did not exceed the predeclared 0.02 rad/s threshold was
reported as no effective turn. No cue, target bearing, neural state, feedback,
or target-dependent command entered the runner.

The canonical run is
`outputs/motor-calibration/20260913T074349-960594600Z`:

- `manifest.json`: exact plan/source SHA-256 values, Git HEAD, Python 3.12.14,
  FlyGym 2.1.0, and MuJoCo 3.9.0.
- `resolved-plan.json`: the complete validated plan used before construction.
- `raw-trials.jsonl`: eight records with all 151 physical samples per trial.
- `report.json`: derived windows, mirror comparison, and technical validation.

An earlier run at `20260913T074236-894694300Z` produced the same physical
results but recorded FlyGym's version as unavailable. It is retained but
superseded by the canonical run, which uses installed-package metadata and
hashes the actual upstream turning-controller source.

## Results

Positive yaw is counterclockwise about world +Z: from the initial +X heading
toward world +Y.

| Fixed command | Transient yaw rate | Settled yaw rate | Net yaw at 3 s | Planar displacement | Maximum tilt |
| --- | ---: | ---: | ---: | ---: | ---: |
| Zero `[0, 0]` | +0.0022 rad/s | +0.00006 rad/s | +0.0065 rad | 0.064 mm | 1.67 degrees |
| Straight `[1, 1]` | +0.1434 rad/s | -0.0049 rad/s | +0.1770 rad | 41.36 mm | 7.85 degrees |
| Left side stronger `[1, 0.5]` | -1.4569 rad/s | **-1.5685 rad/s** | -4.6716 rad | 9.16 mm | 9.13 degrees |
| Right side stronger `[0.5, 1]` | +1.6827 rad/s | **+1.6050 rad/s** | +4.9784 rad | 9.34 mm | 9.35 degrees |

The mirrored settled rates have opposite signs. Their sum is +0.0364 rad/s,
small relative to either magnitude but not zero, so the calibration supports a
clear sign mapping without claiming perfect bilateral symmetry. Straight drive
has a visible startup yaw transient and net offset, then settles below the turn
threshold. The zero condition also settles below threshold.

All four repeat pairs matched exactly across recorded position, wrapped and
unwrapped yaw, and tilt values: maximum scalar difference `0.0`, with a
predeclared tolerance of `1e-12`. All eight planned trials completed, all
recorded values were finite, and each trial constructed a fresh body. These are
technical reproducibility checks, not biological replicates.

## Interpretation and next boundary check

For this body/controller convention:

- `drive[0] > drive[1]` produces negative physical yaw.
- `drive[1] > drive[0]` produces positive physical yaw.
- The existing manual runtime labels are consistent with this: the “left”
  control drives the right-side CPG harder and turns toward +Y.
- The neural decoder's positive `turn` term drives the left side harder and
  therefore maps to negative physical yaw.

The next independent calibration should stimulate the left and right neural
input populations without moving the body, then report the sign of the decoded
`turn` and its named-cell activity. Combining that neural sign table with this
motor table will locate an inversion among sensory lateralization, neural
readout, and the motor adapter without optimizing on the failed orientation
trace.

## Claim boundary

This is an open-loop calibration of the current procedural FlyGym gait on flat
ground. It measures simulated body motion from fixed CPG amplitudes. It does not
establish a natural descending-neuron-to-muscle mapping, learning, target
orientation, robustness across terrains, or general fly behavior.
