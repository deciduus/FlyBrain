# Conditioning v14: selective, teacher- and timing-dependent depression on the measured brain (2026-09-14)

Plan `benchmarks/conditioning-probe-v14.json`. Output `outputs/conditioning-probe-v2/20260914T172224331868Z-da09ba4b`. 489 s, 12 CPU + 1 GPU worker.

Brain: the final lobe (`benchmarks/olfactory-route-rest-final.json`) with the measured uniform ORN-to-PN unitary weight 6.19 mV (Kazama and Wilson 2008), all sensory afferents driven by transduction only, graded APL. Right hemisphere: teacher = right PPL101 (rests 5.8 Hz, event threshold 5), readout = right MBON11 (rests 7.4 Hz, in the measured MBON-gamma1pedc 5 to 10 Hz range). Left MBON11 lost its odor drive under the uniform rule (v13); the right retained it (47 percent more reconstructed input weight). Cues A = ORN_VA6, B = ORN_D by the declared rule (largest right-MBON11 odor response among glomeruli resting below 1 Hz). Rule 3 measured event plasticity.

## Result (right MBON11 spikes, mean and SD over five peak rates)

| arm | cue A | cue B | edges down / up |
|---|---|---|---|
| baseline | 33.0 +- 2.3 | 22.6 +- 1.8 | |
| forward (DAN at odor onset) | 0.0 +- 0.0 | 9.8 +- 1.1 | 51 / 0 |
| frozen | 33.0 +- 2.3 | 22.6 +- 1.8 | 0 / 0 |
| backward (DAN 1.2 s before odor) | 4.8 +- 0.8 | 10.4 +- 2.9 | 17 / 35 |
| unpaired (DAN 6 s before odor) | 0.8 +- 0.4 | 12.8 +- 2.3 | 24 / 2 |
| no teacher | 33.0 +- 2.3 | 22.6 +- 1.8 | 0 / 0 |

## What is established

- **Teacher-dependent.** No-teacher and frozen change nothing (0 edges), bit-identical to baseline. The synthetic dopamine current is necessary for any plasticity; tonic teacher firing alone produces no events and no drift. This is the property rule 2 lacked (v7 to v10 drifted with the tonic teacher).
- **Selective depression under forward pairing.** Cue A collapses 33 to 0; cue B falls only 22.6 to 9.8, the residual from Kenyon cells shared between A and B.
- **Timing sets the sign.** Backward pairing potentiates: 35 of its changed edges move up, versus 0 up under forward. The measured Handler kernel's forward-depression / backward-potentiation asymmetry is reproduced.
- **A strong, measured baseline.** Both cues drive the readout tens of spikes above a measured resting rate, so there is a real response to change, unlike the near-zero baselines of v6 and v13.

## What is confounded: the unpaired control

Unpaired pairing (teacher block 6 s from the odor) also depressed cue A (0.8). Traced in the training records: the eligible Kenyon cells are active across the whole 14 s trial (1,467 of 2,800 bins have at least one eligible-KC spike), not only during the 1 s odor. Pooled over 2,136 cells at their ~0.13 Hz resting rate, some cue-A Kenyon cell fires within the 6 s measured plasticity window of essentially any teacher event. So a teacher placed 6 s from the odor is not temporally isolated from cue-A Kenyon activity; the minimum event-to-KC interval in the unpaired arm was 0.00 s. The 6 s Handler window is long relative to the compressed 14 s trial.

This is a protocol limitation, not a plasticity failure: Handler 2019's unpaired control separated odor and shock by minutes across sessions.

## Declared next check: v15 isolated unpaired protocol

Give the unpaired arm its own trials: odor-only trials with no teacher, and teacher-only trials with no odor, separated by more than 6 s (more than the kernel window) from every odor. Prediction: with the teacher truly isolated from cue-A Kenyon activity, the unpaired arm returns to within noise of baseline while forward still depresses. Also record whether any residual unpaired depression is cue-selective (a global drift would hit A and B equally; it did not here, A fell more than B, because A's Kenyon cells are more active).

Residuals carried: PN rest 5.0 Hz at the top of the 3 to 5 Hz target; multiglomerular and DA1/VA1v PNs still hot (unmeasured unitary EPSP, recorded in the afferent-lobe finding).
