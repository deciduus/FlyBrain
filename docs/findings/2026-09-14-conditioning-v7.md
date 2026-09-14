# Conditioning v7: cues re-declared on the calibrated lobe (2026-09-14)

Plan: `benchmarks/conditioning-probe-v7.json`. Output: `outputs/conditioning-probe-v2/20260914T022106406131Z-d3936bc7`.
Same brain and rule as v6 (`2026-09-14-conditioning-graded.md`); cues A = ORN_DL1, B = ORN_VA6 chosen by the declared rule (nonzero MBON11_L baseline).

## Result (MBON11_L spikes, mean and SD over five peak rates)

| arm | cue A | cue B | A-KC synapse mean fraction | B-KC synapse mean fraction | silent-KC mean fraction |
|---|---|---|---|---|---|
| baseline | 10.4 +- 2.3 | 17.0 +- 2.7 | 1.00 | 1.00 | 1.00 |
| forward (DAN at odor onset) | 35.4 +- 3.5 | 15.6 +- 5.3 | 1.32 | 1.05 | 0.92 |
| frozen | 10.4 +- 2.3 | 17.0 +- 2.7 | 1.00 | 1.00 | 1.00 |
| backward (DAN 1.2 s before odor) | 40.8 +- 1.3 | 18.8 +- 5.2 | 1.35 | 1.08 | 0.92 |
| unpaired (DAN 6 s before odor) | 43.8 +- 1.3 | 19.6 +- 6.2 | 1.37 | 1.09 | 0.92 |
| no teacher current | 53.4 +- 2.3 | 18.0 +- 4.1 | 1.53 | 1.18 | 0.93 |

"A-KC synapses" are the 38 eligible KC-to-MBON11 edges whose Kenyon cell fires to cue A at baseline (60 for B, 718 for neither).

## What it says

- Selectivity works. Only cue A's synapses and cue A's readout moved; cue B stayed within noise in every arm.
- The measured timing order holds. Forward < backward < unpaired < no-teacher for cue A, in every arm, exactly the order Handler 2019 predicts for the teacher's contribution.
- The sign is wrong. Every arm potentiates cue A, most of all the arm with no teacher current. The cause is the endogenous teacher: PPL101 idles at 27 Hz on this lobe (target 5 to 10 Hz), so every cue-A Kenyon cell spike during training is paired with tonic teacher spikes on both sides.
- The measured kernel is asymmetric. Integrating the Handler 2019 kernel over -3 s to +3 s: DAN-before-KC side +3010 ms-units, KC-before-DAN side -1985, net +1024. A tonic, uncorrelated teacher therefore drives net potentiation through the measured rule. The measured teacher pulses subtract from that drift (forward lowest), but 27 Hz of tonic pairing outweighs five 100 ms pulses.
- The frozen arm matches baseline exactly; weight reset and source hashes checked.

## Declared next check

Calibrate the PPL101 resting rate to the measured value (source being verified: `docs/research/2026-09-14-dan-resting-rate.md`). No change to the rule or the cues. Prediction: the no-teacher drift falls roughly in proportion to the teacher rate; forward pairing should then depress cue A below baseline while backward pairing potentiates it, with cue B unchanged.

Residual carried: KC responder fraction 2 to 5% (low edge).
