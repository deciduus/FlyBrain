# Conditioning v6 on the graded-APL calibrated lobe (2026-09-14)

Plan: `benchmarks/conditioning-probe-v6.json`. Output: `outputs/conditioning-probe-v2/20260914T012126870128Z-b9ebca22`.
Brain: calibrated resting lobe with graded APL (scale 0.0005, `docs/findings/2026-09-14-apl-lower-bound.md`).
Rule: measured Handler 2019 timing kernel. Resting ORN drive present in every bin.

## Result (MBON11_L spikes, mean and SD over five peak rates)

| arm | cue A (ORN_DM5) | cue B (ORN_VA6) | changed edges |
|---|---|---|---|
| baseline | 0.2 +- 0.4 | 17.0 +- 2.7 | - |
| forward (DAN at odor onset) | 0.0 | 11.0 +- 3.7 | 123 (64 down, 51 up) |
| frozen | 0.2 +- 0.4 | 17.0 +- 2.7 | 0 |
| backward (DAN 1.2 s before odor) | 0.0 | 8.6 +- 3.6 | |
| unpaired (DAN 6 s before odor) | 0.0 | 5.0 +- 3.7 | |
| no teacher current | 0.0 | 7.8 +- 4.0 | |

## What it says

- Cue A had no baseline response. On this lobe ORN_DM5 drives 0 to 1 MBON11_L spikes, so there was nothing to depress. The v6 cue rule was set on an older brain (slow-inhibition run, `2026-09-13-slow-inhibition.md`) and no longer selects a usable cue.
- Cue B, never paired, fell in every learning arm, including the arm with no teacher current. That is drift from the endogenous PPL101 activity (27 Hz at rest, above the 5 to 10 Hz target) acting through the timing rule on cue-B Kenyon cells that fire during training. It is not the forward-versus-backward pattern Handler 2019 measured.
- Frozen equals baseline exactly: the readout is deterministic and the plasticity is the only difference between arms.
- Selective learning is not demonstrated.

## Screen of the current lobe (graded run `outputs/olfactory-route/20260914T011731357375Z-17ee5493`)

MBON11_L baseline spikes per cue: DL1 12, VA6 11, D 2, DL5 1, all others 0. MBON11_R responds to every cue (16 to 50), but the teacher is left PPL101 and the readout is left MBON11.

## Declared next check: v7

`benchmarks/conditioning-probe-v7.json`. Cue rule re-declared on the current lobe: the two ORN types with a nonzero MBON11_L baseline, A = ORN_DL1, B = ORN_VA6. Kenyon cell overlap is 72 cells (57% of A), recorded before the run; the size of the B change is a measurement, not a target. Everything else unchanged.

Residuals carried: PPL101 resting rate 27 Hz versus 5 to 10 Hz target (drives the no-teacher drift); KC responder fraction 2 to 5% (low edge).
