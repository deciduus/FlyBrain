# The afferent lobe: sensory neurons are driven by transduction only (2026-09-14)

Rule `afferent_input_zero`: the fast weight of every synapse onto a sensory neuron is zero. Spike initiation of a primary sensory neuron is peripheral; the connectome's inputs onto it land on its axon terminal and act on release, which the presynaptic-inhibition mechanism carries for the olfactory case (Olsen and Wilson 2008; Root 2008). Two configurations, declared in order:

1. `benchmarks/olfactory-route-rest-afferent.json`: olfactory class only (2,639 cells).
2. `benchmarks/olfactory-route-rest-afferent-all.json`: every sensory superclass (about 17,000 cells). Feedback synapses onto photoreceptor terminals exist and shape lamina output; that graded effect is a recorded omission.

## What each fixed

| check | graded lobe (before) | olfactory-only afferent | all-afferent |
|---|---|---|---|
| ORN rest, 12 s | DC1 ignites to 74 Hz, most types silenced to 1 Hz | 6 to 8 Hz, all types | 6 to 8 Hz |
| KC rest, 12 s | 0.2 rising to 0.9 Hz | 0.0 | 0.0 |
| PPL101 rest, 12 s | 27 rising to 150 Hz | 4 to 25 Hz | 0 to 12 Hz (15 Hz mean, left cell) |
| MBON11_L rest | 0 rising to 20 Hz | 0 | 0 |
| own-glomerulus PN to odor | 107 to 235 Hz | 88 to 202 Hz | 88 to 200 Hz |
| KC responders | 2.5 to 6% | 1.9 to 4.7% | 1.6 to 4.5% |
| MBON11_L to odor | VA6 11, DL1 12 | VA6 11, D 8, DL1 4 | VA6 16, D 7, DL1 3 |
| teacher after a potentiated-MBON11 odor burst | (not tested) | locks at 125 Hz for 8 s | returns to about 10 Hz |
| 12 s rest wall time | 4 min | 41 s | 40 s |

Runs: `outputs/long-rest/20260914T034004753293Z-07b2d451` (graded, before), `outputs/long-rest/20260914T034301846670Z-a7a3b790` (olfactory-only 12 s rest, `benchmarks/long-rest-afferent.json`), `outputs/olfactory-route/20260914T034304820724Z-5ba5ce73` (olfactory-only screen), `outputs/long-rest/20260914T040547725020Z-e8d8bc64` (loop trace, olfactory-only, forward weights: 700 gnathal cells and pharyngeal gustatory afferents at 100 to 210 Hz drove PPL101 through GNG321 and SMP026), `outputs/long-rest/20260914T040835401818Z-532f2562` (loop trace, all-afferent: closed), `outputs/long-rest/20260914T041604003065Z-d181c128` (all-afferent 12 s rest with per-bin teacher counts), `outputs/olfactory-route/20260914T041230987131Z-30db8766` (all-afferent screen).

## Measured against targets

- ORN rest 5 to 10 Hz declared: met. PN rest 1.2 Hz against 3 to 5 Hz: low, carried. KC rest about 0: met. PPL1-gamma1pedc 20.1 Hz measured (Huang 2024): 15 Hz left, 8.5 Hz right, near. MBON-gamma1pedc 5 to 10 Hz: 0.3 Hz, low, carried.
- The central-complex heading ring still sits at PEN 178 Hz, EPG 63 Hz, Delta7 44 Hz at rest. Outside the olfactory rules; to be calibrated against measured rates.

## Teacher resting statistics (for rule 3)

PPL101_L over 12 s: 15.1 Hz; sliding 100 ms window maximum 8 spikes, non-overlapping window mean 1.51, SD 1.60, max 6. Rule 3's event threshold is declared as this maximum (8).

## Next

Conditioning v10 (rule 2, the per-spike kernel) on this lobe as the controlled comparison, then v11 (rule 3, the measured event rule, `docs/research/2026-09-13-timing-rule-spec.md`).
