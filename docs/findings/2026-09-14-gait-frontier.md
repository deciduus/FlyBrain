# Walking step 4 (first pass): the connectome LIF does not self-generate a gait (2026-09-14)

Probe: inline (logged to the backend activity feed). The living calibrated brain (final lobe, resting drive) with the damped kernel; leg motor-neuron output binned per 50 ms per leg over 2.5 s; tripod coordination measured as the correlation between tripod A (front-left, mid-right, hind-left) and tripod B (the other three). Walking is a strong negative correlation (the tripods alternate).

## Result

| drive | leg motor rate | tripod A-vs-B corr |
|---|---|---|
| rest, no command | 1.6 Hz/cell | +0.80 |
| DNp09 forward command (2 cells, +40) | 1.6 Hz/cell | +0.69 |
| all 1314 descending neurons +25 | 11.1 Hz/cell | +0.57 |
| all 1314 descending neurons +60 | 19.1 Hz/cell | +0.18 |

- A bare brain with no input is fully silent (motor neurons 0 Hz); the living brain with resting drive gives ~1.6 Hz motor tone, the correct standing state.
- The two tripods are co-active (positive correlation), not alternating. There is no walking rhythm.
- A canonical forward-walking command (DNp09, two cells) does not change the pattern.
- Driving all descending neurons only ramps the motor rate; the tripods stay co-active and the per-leg variability falls (more tonic, not more rhythmic).

## Interpretation

The static connectome run as a plain leaky integrate-and-fire proxy does not spontaneously produce the alternating tripod rhythm of walking, and no single or bulk descending drive evokes it here. This is the expected frontier: walking rhythm in the fly comes from central-pattern-generator dynamics in the ventral nerve cord (rebound, spike-frequency adaptation, reciprocal inhibition with the right time constants), which the plain LIF proxy does not carry. This is the same class of gap the antennal lobe had before its measured dynamics were added; it is a research arc, not a quick fix.

## Honest status of walking

- Step 1 (motor-output map): done.
- Step 2 (a leg moves from its own motor neurons): done, sign validated (`2026-09-14-body-step2.md`).
- Step 4 (VNC self-generates a coordinated gait): not reached. The proxy holds a standing posture but does not oscillate.

## Paths forward (each a real arc)

1. **Calibrate VNC rhythm dynamics from measurement**, as the antennal lobe was: source the leg motor-circuit adaptation, post-inhibitory rebound and reciprocal-inhibition time constants and add them to the kernel for VNC cells, then retest for emergent rhythm.
2. **Search descending commands** with a proper locomotor set (bilateral BDN/oviDN/DNg, the moonwalker MDN for backward) rather than single cells, under the calibrated dynamics.
3. **Interim embodiment already works**: the existing bridge walks the body on a central-pattern-generator gait modulated by the brain's output. Pure connectome-generated gait is the open goal beyond it.
