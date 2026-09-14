# Conditioning v8: tonic subtraction, invalidated by an unstable teacher (2026-09-14)

Plan: `benchmarks/conditioning-probe-v8.json`. Output: `outputs/conditioning-probe-v2/20260914T031811334432Z-fb4c98a8`.
Same brain and cues as v7. Rule change: the teacher signal is observed count minus the expected tonic count (27.0 Hz, the screen's 0.5 s resting rate). First run on the process-parallel driver (`scripts/run_conditioning_probe_par.py`, 5 workers): 1002 s against 2302 s serial; bit-exact on the 14 files the earlier parallel attempt completed.

## Result (MBON11_L spikes, mean and SD over five peak rates)

| arm | cue A | cue B |
|---|---|---|
| baseline | 10.4 +- 2.3 | 17.0 +- 2.7 |
| forward | 63.8 +- 3.3 | 27.8 +- 2.2 |
| frozen | 10.4 +- 2.3 | 17.0 +- 2.7 |
| backward | 38.6 +- 2.6 | 14.0 +- 3.0 |
| unpaired | 46.0 +- 4.6 | 12.8 +- 3.6 |
| no teacher | 62.8 +- 2.9 | 18.6 +- 6.5 |

Worse than v7 in every arm, and the timing order is gone.

## Why: the teacher is not at 27 Hz during training

Teacher (PPL101_L) rate in the 7 s lead of each training trial, and MBON11_L with it:

| arm, trial | teacher lead Hz | teacher during odor (spikes/s) | MBON11 lead Hz |
|---|---|---|---|
| frozen 0 | 48 | 178 | 15 |
| frozen 1 | 152 | 172 | 0.3 |
| frozen 2 | 153 | 176 | 14 |
| forward 0 to 2 | 44 to 46 | 88 to 99 | 38 to 56 |
| no teacher 0 | 44 | 60 | 38 |
| no teacher 1, 2 | 149 to 150 | 147 to 153 | 10 to 42 |

- The teacher sits in one of two states, about 45 Hz or about 150 Hz, never at the 27 Hz measured over the screen's 0.5 s pre-window. Measured in vivo: 20.1 +- 1.0 Hz (Huang 2024).
- MBON11 and PPL101 move together, consistent with the MBON-gamma1pedc to PPL1 feedback Huang 2024 describes. With plasticity on, potentiating MBON11 suppresses the teacher; a teacher below the subtracted tonic rate gives a negative signal, which through K(0) < 0 potentiates again. That is the positive loop that made forward the worst arm.
- Subtracting a fixed tonic rate is therefore unsupported here: the quantity it assumes (a stable resting teacher) does not exist in this brain. The code path stays (`teacher_tonic_hz`, default 0) but no plan should use it until the teacher rests where the fly's does.

## What this changes

The next defect is not in the learning rule. It is a calibration defect of the mushroom-body output loop: the teacher does not rest at its measured rate over seconds, and the 0.5 s screens could not see it. Declared next check: `benchmarks/long-rest-graded.json` (12 s at rest, class and readout rates per 500 ms) to see which cells leave rest first and when.

Residuals carried: KC responder fraction 2 to 5%.
