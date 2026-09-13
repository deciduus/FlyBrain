# Measured timing rule: the rule behaves as measured; the readout does not depend on the synapse

September 13, 2026. Two runs of the odor conditioning probe with plasticity
rule 2, the measured KC-to-MBON timing kernel
([spec](../research/2026-09-13-timing-rule-spec.md)), on the declared
calibrated brain with odor cues. No learning rule other than the declared one,
no body, encoder or observer participated.

## Run 3: original teacher pulses, onset-phase readout

[20260913T215116Z](../../outputs/conditioning-probe-v2/) (plan
`benchmarks/conditioning-probe-v3.json`). Four 20 ms teacher pulses as in the
first attempts. Readout repeated at five odor-onset phases.

- The onset-phase repeats gave identical responses (SD 0.0): a fresh silent
  brain is shift-invariant, so a delayed onset only translates the whole run.
  The variance estimate was void; discarded as a method.
- No arm potentiated. The driven teacher spikes (9 to 22 per arm) were
  outnumbered by the teacher's own odor response (about 100), which sits at
  ISI near zero and depresses. The protocol did not resemble the source's.

## Run 4: Handler-matched teaching block, odor-strength readout

[20260913T220133119930Z-faf8bfd9](../../outputs/conditioning-probe-v2/20260913T220133119930Z-faf8bfd9/run.json)
(plan `benchmarks/conditioning-probe-v4.json`), complete, all technical checks
passed. Teacher: five 100 ms pulses with 20 ms gaps at current 30 (about
133 Hz), as in Handler 2019; forward at ISI 0, backward at ISI -1.2 s,
unpaired at -6.6 s with a 7 s trial lead. Readout: each cue at five declared
peak rates (64 to 72 Hz), mean and SD.

| Arm | Edges changed | Mean weight fraction | Edges above 1.1 | MBON11 L test A (baseline 31.8 +/- 8.6) | test B (baseline 33.0 +/- 13.3) |
| --- | ---: | ---: | ---: | --- | --- |
| forward | 702 | 0.320 | 0 | 32.8 +/- 2.9 | 28.2 +/- 15.6 |
| frozen | 0 | 1.000 | 0 | 31.8 +/- 8.6 | 33.0 +/- 13.3 |
| backward | 242 | 1.054 | 168 | 32.6 +/- 9.6 | 33.0 +/- 16.1 |
| unpaired | 231 | 0.922 | 0 | 38.4 +/- 7.6 | 39.6 +/- 6.2 |
| no teacher current | 219 | 0.940 | 0 | 35.0 +/- 7.0 | 40.0 +/- 7.3 |

The rule now does what the measurement says: forward pairing depresses,
backward pairing potentiates and nothing else does, unpaired and
no-teacher arms show only the small depression the endogenous odor response
of the teacher produces at ISI near zero. The forward arm cuts the eligible
edges, 61 percent of MBON11's excitatory input weight, to a third.

The MBON11 response does not move. Every arm's test A and B lie within the
baseline noise band.

## Why: the readout cell is driven by the dopamine neurons

Synaptic drive onto MBON11 L during a baseline odor A test, summed as weight
times presynaptic spikes over the response window (fresh calibrated brain):

| Source class | Edges | Active | Drive |
| --- | ---: | ---: | ---: |
| DAN (PPL1 and PAM types) | 61 | 12 | +6,559 |
| KCg (eligible set) | 805 | 145 | +951 |
| OA-VPM (octopamine) | 3 | 3 | +464 |
| DPM (serotonin) | 2 | 2 | +178 |
| KCab | 1,121 | 16 | +24 |
| MBONs | 25 | 14 | -1,579 |
| APL | 2 | 2 | -1,035 |

Positive drive 8,255 units, of which 79 percent comes from dopamine neurons
and 8 percent from octopamine and serotonin cells. The eligible Kenyon cell
synapses supply 12 percent. The proxy treats modulator cells as fast
excitatory synapses (the source sign rule gives every non-fast transmitter
+1). In the fly, dopamine at this synapse acts through Dop1R1 and Dop2R
G-protein pathways over hundreds of milliseconds and longer; that action is
exactly the plasticity being modeled, not a fast EPSP. So the model's MBON
fires to odor because its teachers fire to odor, and no change at the
Kenyon cell synapse can show.

## Declared next step

Modulator cells (consensus dopamine, octopamine, serotonin; about 1 percent
of total graph weight) carry zero fast weight and remain teaching signals
only (`benchmarks/olfactory-route-measured-mod.json`). Predictions: the
olfactory regime is unchanged within noise; MBON11's odor response becomes
Kenyon-cell-driven; the forward arm then lowers the A response beyond twice
the baseline SD with B unchanged. Recorded before the run.
