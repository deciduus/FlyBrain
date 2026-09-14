# Conditioning v12: unpaired control still depresses; cause is projection-neuron rest (2026-09-14)

Plan `benchmarks/conditioning-probe-v12.json` (v11 with an 11 s trial lead). Output `outputs/conditioning-probe-v2/20260914T045524559987Z-04ab8418`. Four GPU workers (bit-exact OpenCL kernel); 976 s.

| arm | cue A | cue B | edges down / up |
|---|---|---|---|
| baseline | 10.0 +- 5.1 | 7.6 +- 0.9 | |
| forward | 0.0 | 3.4 +- 1.8 | 92 / 2 |
| frozen | 10.0 | 7.6 | 0 / 0 |
| backward | 20.4 +- 3.8 | 5.4 +- 1.8 | 49 / 44 |
| unpaired | 0.2 +- 0.4 | 5.2 +- 1.9 | 81 / 7 |
| no teacher | 10.0 | 7.6 | 0 / 0 |

- Backward now potentiates cue A 2x (Handler +1.55 at -1.2 s): the measured direction and near the measured size.
- Forward, frozen and no-teacher as in v11.
- Unpaired still abolishes cue A, with the teacher block now 6.4 s from any odor.

## Cause

In the unpaired arm, 43 of the 49 cue-A responder synapses were depressed. In the 5.5 s before the teacher block, 27 to 41 of the 792 eligible Kenyon cells spiked spontaneously (about 200 spikes per trial), and those are the cue-A responders. A spontaneous spike within 6 s before an event is a forward pairing under the rule; one credit per (KC, event) does not distinguish a lone spike from an odor burst.

Why those Kenyon cells spike at rest: their projection-neuron inputs rest at 30 Hz. Over 12 s of rest (`outputs/long-rest/20260914T041604003065Z-d181c128`), PN types VA2, DM1 and DP1m sit at 30 to 35 Hz, DC1, DC4, DL5, DL1, VL2a, DA4m at 15 to 19 Hz, while the median PN type rests at 1.0 Hz. Resting rate correlates with the graph's total ORN contact weight per PN (r = 0.85, 64 PN types; 400 to 2,100 weight units per PN), not with the number of ORNs in the glomerulus (r = 0.06). The proxy applies one gain per ORN contact everywhere. Kazama and Wilson 2008 measured that unitary ORN-to-PN strength varies across glomeruli inversely with ORN number so that total drive is matched; the exact per-glomerulus values are being extracted (`docs/research/2026-09-14-orn-pn-scaling.md`, pending) before any rule is declared.

## Two candidate corrections, to be decided by the measurement

1. Per-glomerulus ORN-to-PN scaling from Kazama and Wilson 2008 (a class-specific rule correcting a measured wiring fact): PN rest should then fall toward the 3 to 5 Hz target for every glomerulus and the hot Kenyon cells go quiet.
2. A Kenyon-cell burst requirement in rule 3. Rejected for now: the resting sliding 100 ms maximum for Kenyon cells on this brain is 3 spikes, inside the odor-burst range (1 to 7), so no measured threshold separates them.

Residual recorded: PN rest is still low overall (median 1.0 Hz against 3 to 5 Hz) while a few glomeruli are far too high.
