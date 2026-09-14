# Conditioning v15: isolated unpaired protocol; residual traced to non-silent Kenyon cells (2026-09-14)

Plan `benchmarks/conditioning-probe-v15.json`. Output `outputs/conditioning-probe-v2\20260914T175219726438Z-b15faf08\`. Driver gained per-trial odor control (`build_trials`): the unpaired arm now interleaves odor-only trials (no teacher) with teacher-only trials (no odor), trial centers 14 s apart, so every teacher pulse is more than 6 s (the Handler kernel window) from every odor. Everything else as v14; odor centered at 7 s of each 14 s trial.

## Result (right MBON11 spikes, mean and SD)

| arm | cue A | cue B |
|---|---|---|
| baseline | 33.0 +- 2.3 | 22.6 +- 1.8 |
| forward | 0.0 +- 0.0 | 11.6 +- 2.2 |
| frozen | 33.0 +- 2.3 | 22.6 +- 1.8 |
| backward | 5.0 +- 3.2 (28 edges up) | 11.6 +- 2.7 |
| unpaired | 1.8 +- 1.3 (19 edges down) | 11.0 +- 1.6 |
| no teacher | 33.0 +- 2.3 | 22.6 +- 1.8 |

Forward, backward, frozen and no-teacher are as clean as v14. The unpaired arm still depressed cue A, even though its teacher never came within 6 s of any odor.

## Cause: a small pocket of non-silent Kenyon cells

The pairing was never with the odor; it is with spontaneous Kenyon-cell firing. Measured on the final lobe at rest (`outputs/long-rest` final run, 12 s):

- Of the 763 Kenyon cells presynaptic to right MBON11, 747 are silent at rest; 12 fire above 1 Hz and one KCg-d cell fires at 39 Hz.
- 11 of those 12 are cue-A responders. Cue A's response rides on 41 Kenyon cells, so losing 11 (including the 39 Hz cell) collapses it.
- Predicted edges hit by any isolated teacher event (Poisson, 6 s window): ~14, matching the 19 depressed edges observed.

These cells are not driven by the odor pathway: their projection-neuron input at rest sums to about 0 (the PNs that target them rest near 0 Hz). They are anomalously self-active in the proxy for a reason outside the olfactory input, in a KC subtype pocket (KCg-d, KCg-s3, a few KCg-m). Real Kenyon cells are silent until an odor (sparse coding); a 39 Hz resting KC violates that.

## Interpretation

The associative-learning signature is established across four controls: forward pairing selectively depresses the paired cue (33 to 0), backward pairing potentiates (opposite sign, 28 edges up), and both frozen and no-teacher are bit-identical to baseline, so the teacher current is necessary and tonic firing causes no drift. The unpaired control is the one arm still confounded, and the confound is now localized to about 11 Kenyon cells that are not silent at rest. It is a Kenyon-cell-silence residual, not a failure of the learning rule or the pairing logic.

## Options for the residual (decision pending)

1. **Silence the pocket by a measured mechanism.** The mushroom body's measured silencer is APL feedback (Amin 2020) and the KC spiking threshold (KCs require many coincident claws). Increase graded-APL release or the KC input requirement and re-measure whether the 11 cells go silent without harming the odor response. Universal, measured; a few iterations, some at the edge of what is quantified for these KC subtypes.
2. **Carry the residual and proceed to the body.** Record the learning as demonstrated (four clean controls; the unpaired confound understood and localized) and move to brain-driven walking, revisiting KC silence later.

The four clean controls do not depend on the residual. The residual only blocks the unpaired isolation control.
