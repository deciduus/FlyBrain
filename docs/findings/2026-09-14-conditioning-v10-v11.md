# Conditioning v10 and v11: the per-spike kernel versus the measured event rule (2026-09-14)

Brain: all-afferent lobe (`benchmarks/olfactory-route-rest-afferent-all.json`, `2026-09-14-afferent-lobe.md`). Cues by rule: A = ORN_VA6, B = ORN_D. Driver: process-parallel, one GPU worker (bit-exact OpenCL kernel, `2026-09-14-gpu-kernel.md`).

## v10: rule 2 (Handler kernel applied per DAN spike)

Plan `benchmarks/conditioning-probe-v10.json`; output `outputs/conditioning-probe-v2/20260914T041815240185Z-e6b21720`. Teacher during training: 15 to 24 Hz in every arm (no persistent high state; the loop is closed).

| arm | cue A | cue B |
|---|---|---|
| baseline | 10.0 +- 5.1 | 7.6 +- 0.9 |
| forward | 66.2 | 9.2 |
| frozen | 10.0 | 7.6 |
| backward | 68.0 | 10.2 |
| unpaired | 54.4 | 12.2 |
| no teacher | 62.0 | 11.2 |

As predicted: with the teacher at its measured tonic rate, the per-spike kernel's net-positive integral potentiates cue A about 6x in every arm, teacher or not. The fly does not do this (Berry 2012, 2018; Huang 2024; `docs/research/2026-09-14-dan-dose-plasticity.md`). Rule 2 is retired.

## v11: rule 3 (measured event rule, `flybrain/event_plasticity.py`, spec Rule 3)

Plan `benchmarks/conditioning-probe-v11.json`; output `outputs/conditioning-probe-v2/20260914T044023948177Z-77d078f0`. Event threshold: more than 8 teacher spikes in a sliding 100 ms window (the resting maximum on this brain). Events occurred only inside the teacher pulses in every arm (17, 15, 18 events; none in the no-teacher arm).

| arm | cue A | cue B | edges down / up |
|---|---|---|---|
| baseline | 10.0 +- 5.1 | 7.6 +- 0.9 | |
| forward (DAN at odor onset) | 0.0 +- 0.0 | 6.0 +- 1.2 | 93 / 3 |
| frozen | 10.0 | 7.6 | 0 / 0 |
| backward (DAN 1.2 s before odor) | 12.0 +- 2.2 | 4.6 +- 2.6 | 61 / 43 |
| unpaired (DAN 6 s before odor) | 0.0 +- 0.0 | 7.2 +- 1.3 | 82 / 10 |
| no teacher | 10.0 | 7.6 | 0 / 0 |

- Forward pairing abolishes the cue A response; cue B stays within noise. Selective depression, the measured direction.
- No teacher: nothing changes. Tonic firing yields no events; the drift of v7 to v10 is gone.
- Frozen equals baseline exactly.
- Backward: cue A up 20 percent, within one SD; the measured +1.55 is not reached. Events at -1.2 to -0.6 s credit KC spikes at lags 0.6 to 2.2 s where the measured curve falls from +1.55 to about +0.6, and the ISI-0 side of the same events (the odor's own 5 ms bins) contributes nothing here. Recorded as under-potentiation; not tuned.
- Unpaired depressed cue A. Protocol defect, not a rule defect: trials were 10 s apart, so the unpaired teacher block sat 2.5 to 3.5 s after the previous trial's odor, which the measured kernel scores as a forward pairing (change about -0.45). v12 (`benchmarks/conditioning-probe-v12.json`) uses an 11 s lead so the block is 6.4 s from any odor.

## What this is

The first run in which the brain rests at measured rates for the whole protocol, the teacher rests at its measured rate, the rule is the measured pairing rule, and forward pairing produces selective depression with clean frozen and no-teacher controls. The unpaired control is pending v12.
