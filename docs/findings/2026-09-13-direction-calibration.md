# Directional calibration: fixed BCI bias remains

The canonical independent runs are the neural calibration at
[`outputs/neural-calibration/20260913T074744706284Z-a8545de4`](../../outputs/neural-calibration/20260913T074744706284Z-a8545de4/run.json)
and the body motor calibration at
[`outputs/motor-calibration/20260913T074349-960594600Z`](../../outputs/motor-calibration/20260913T074349-960594600Z/report.json).
The combined static report is
[`outputs/direction-calibration/report.html`](../../outputs/direction-calibration/report.html).

## What was fixed before the runs

The neural run used a fresh NativeBrain for each of 15 conditions: dark-retina
background, source-annotation left and right retinal-population controls, eight
canonical beacons from -180° through +135°, and four fresh-construction repeats.
Every condition ran 1.0 simulated second as 50 observations of four 5 ms native
steps. The final 0.5 s is summarized. The exact float32 luminance hashes, native
low-pass receptor state, `NativeBrain.drive[retina]`, selected per-cell readouts,
and safe type/side sums are retained in the raw run.

The production encoder's 0.12 beacon width was used. Its same-relative
cue/heading and ±π seam vectors matched exactly; all four mirrored repeats had
matching initial state hashes, input hashes, and neural/input records. The body
was off for the neural calibration. Learning was not invoked.

The body run independently held the current FlyGym controller and physics fixed
while applying open-loop CPG drives. It has no neural cue or feedback input.

## Observations

The fixed visual-neuron BCI decoder's late turn value was **positive under dark
retinal luminance (+0.2505)** and for each canonical beacon (**+0.080 to
+0.477**). The selected annotation-side controls do move this readout:

| Retinal input | Late DNp20 L / R rate (Hz) | Fixed turn | Fixed forward |
| --- | ---: | ---: | ---: |
| Dark background | 7.87 / 20.40 | +0.251 | 0.357 |
| Left population | 30.04 / 17.48 | -0.250 | 0.771 |
| Right population | 5.03 / 48.02 | +0.860 | 0.689 |
| Beacon -90° | 24.84 / 28.64 | +0.080 | 0.778 |
| Beacon +90° | 13.57 / 37.73 | +0.477 | 0.734 |

The recorded production decoder therefore responds to annotation-side controls,
but the present canonical beacon set does not cross zero. A coordinate convention
change by itself cannot remove that background-positive output.

The natural-role comparator remained exactly quiet in these conditions: DNa02,
DNp09, and MDN late rates and its derived turn/forward values were zero. This
does not show that the cells are universally silent; it only records this
fixed-dynamics, one-second input protocol.

The physical motor pair had the expected opposite signs: left-side-stronger
`[1, 0.5]` settled at **-1.5685 rad/s**, and right-side-stronger `[0.5, 1]`
settled at **+1.6050 rad/s**. In the present adapter, positive neural turn
increases the left CPG amplitude, which this motor run maps to negative physical
yaw. This locates the present downstream sign convention; it does not identify a
natural neural-to-muscle relation.

## Important causal limits

The background has zero retinal luminance and zero recorded receptor drive, but
the native call retains tonic lamina bias `12.0`. It is therefore **not** a
no-external-neuron-drive control. Its late mean activity was 5,358.8 spikes and
5,137.1 active neurons per 20 ms observation, consistent with that distinction.

The retinal projection uses inferred UV coordinates and a simplified spiking
proxy. The effective receptor drive is the actual native post-low-pass value,
with the recorded source transform `30*luminance/(0.02+luminance)`, not a claim
about calibrated fly photoreceptor physiology. No learning, body behavior,
closed-loop orientation, or biological directional competence has been shown.

Root's later world-beacon convention change should be frozen first, then tested
only on the reserved ±22.5°, ±67.5°, ±112.5°, and ±157.5° bearings. Nothing in
this calibration establishes that the change will solve the positive BCI bias.

## Provenance and retained superseded attempts

The final neural run verified its source and plan hashes were unchanged from
start to finish. Key SHA-256 values are:

| Artifact | SHA-256 |
| --- | --- |
| Neural calibration plan | `a6818bb244e2dc1f68ea2c33da8de76856b31978c0e7131a51ea99eb1c2aecbf` |
| MaleCNS graph | `f4d41f011e97e510761d011634891b1c082f61f91463eb586ee9cf8c6371b1d1` |
| Native kernel | `57d47568a47322353a5147e3aa4792b4516c912b204bcb910d261e4a5d2cc802` |
| Annotation table | `2177e246113e4cfbf1e7772ec37c6da1955ff22e8063d0b1f833101f99a9a3b2` |
| Neural runtime source | `acb1f4c7cee6859a83846cf157ce246ed7ff96ce0baf0edd9eeb65a328f0cb6e` |
| Motor calibration plan | `3e056a959093651d1cbf230056d80d93657fca8cba12aacbda1c4321083c9723` |
| FlyGym turning-controller source | `385f1b0169c60f0f241a63e0b4f4112aa1c4e65e4b9aec7e5b38cee8cdc6b1b7` |

Two neural attempts remain available for audit and are not pooled with the
canonical result:

- `20260913T074426778678Z-12f928c7` is labelled
  `superseded_wrong_parameter_baseline`: it used beacon width 0.6 rather than
  the production default 0.12.
- `20260913T074620119976Z-b0c49088` is labelled
  `superseded_repeat_comparison_included_wall_timing`: its first repeat gate
  incorrectly included nondeterministic wall timing. Its raw values are
  retained; the canonical run compares neural/input records while explicitly
  excluding wall-clock timing.
