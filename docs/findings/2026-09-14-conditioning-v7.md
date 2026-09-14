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
- The sign is wrong. Every arm potentiates cue A, most of all the arm with no teacher current. The cause is the endogenous teacher: PPL101 idles at 27 Hz on this lobe (the measured in vivo rate is 20.1 +/- 1.0 Hz, Huang 2024, so the rate itself is close; the earlier note of a 5 to 10 Hz target was the MBON target, misapplied), so every cue-A Kenyon cell spike during training is paired with tonic teacher spikes on both sides.
- The measured kernel is asymmetric. Integrating the Handler 2019 kernel over -3 s to +3 s: DAN-before-KC side +3010 ms-units, KC-before-DAN side -1985, net +1024. A tonic, uncorrelated teacher therefore drives net potentiation through the measured rule. The measured teacher pulses subtract from that drift (forward lowest), but 27 Hz of tonic pairing outweighs five 100 ms pulses.
- The frozen arm matches baseline exactly; weight reset and source hashes checked.

## Declared next check

The teacher rate is near its measured value, so the defect is in how the rule reads the teacher. Handler 2019 measured the kernel with DAN pulses on top of tonic firing; the faithful reading pairs KC spikes with the teacher's deviation from its tonic rate. v8 (`benchmarks/conditioning-probe-v8.json`) subtracts this brain's own measured PPL101 resting count per bin (27.0 Hz) before pairing; dips below rest carry the opposite sign (Huang 2024: sucrose lowers PPL1-gamma1pedc from 17.0 to 13.2 spikes/s). Prediction: no-teacher within noise; forward depresses A; backward potentiates A; B unchanged.

Residual carried: KC responder fraction 2 to 5% (low edge).
