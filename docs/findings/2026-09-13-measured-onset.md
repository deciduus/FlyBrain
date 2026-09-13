# Measured odor onset: the burst is not a step artifact

September 13, 2026. The all-measured antennal-lobe configuration
([finding](2026-09-13-measured-antennal-lobe.md)) driven through the measured
ORN transduction from `flybrain/odor_world.py` (diffusion pulse; receptor
model of Gorur-Shandilya et al. 2017; spike filter of Nagel and Wilson 2011;
constants and sources in `benchmarks/odor-world.json`) instead of a
constant-current step. Peak rate 68 Hz, reached about 1 s after onset; 10 Hz at
50 ms, 41 Hz at 200 ms. Ten antennal ORN types (five palp types of the original
eleven are excluded by the receptor index; the stride list was extended in
order). No learning rule, body, encoder or observer participated.

Run: [20260913T200044707847Z-19b10436](../../outputs/olfactory-route/20260913T200044707847Z-19b10436/run.json), complete.

| Measure | Value over the 9 types that responded | ORN_VM6l (14 cells) |
| --- | ---: | ---: |
| Sustained after offset | 0 of 9 | no |
| Whole-graph spikes, first 100 ms of odor | 43 to 173 | 15 |
| Whole-graph spikes, 100 to 200 ms | 18,000 to 73,000 | 31 |
| Whole-graph spikes, 200 to 300 ms | 52,000 to 87,000 | 59 |
| Whole-graph spikes, last 100 ms of odor | 16,000 to 20,000 | 16 |
| Kenyon cells active in the first 200 ms | 1,460 to 3,297 (36 to 81%) | 0 |
| Kenyon cells active in the last 500 ms | 155 to 298 (3.8 to 7.3%) | 0 |
| Kenyon cells common to all 9 / union, last 500 ms | 0 / 366 | |
| MBON11 L spikes during odor | 75 to 88 | 0 |

## What this shows

- The graded onset delays the burst by about 100 ms and does not remove it.
  Once ORN rates pass roughly 10 to 20 Hz the lobe ignites within 100 ms and
  recruits most Kenyon cells, exactly as with the step. The burst is a
  property of the network gain, not of the input shape.
- After the burst, with adaptation built up, the steady odor response is the
  best seen so far: 3.8 to 7.3 percent of Kenyon cells, no cell common to all
  nine odors (366 in the union), settling to silence within 200 ms of offset.
- The smallest type, 14 ORN_VM6l cells, never ignites the lobe and evokes no
  projection neuron or Kenyon cell response at all; between 14 and 16 driven
  cells the outcome flips from nothing to everything. There is still no
  graded regime.

The projection-neuron-to-Kenyon-cell stage was checked in the source graph
for completeness: 22,586 edges, 5.9 PN inputs per Kenyon cell, unitary peak
0.74 mV (90th percentile 1.34 mV) against a 7 mV threshold; no single PN
spike can fire a Kenyon cell. Kenyon cells fire in the burst because every
projection neuron fires, not because that synapse is too strong.

## Interpretation

Every retrieved antennal-lobe measurement is now in the proxy and the graph
settles. What remains is an all-or-nothing onset gain in the lobe. In the
fly, projection neurons of glomeruli without ORN input receive lateral
excitation but the population response is normalized (Olsen et al. 2010,
divisive normalization scaling with total ORN activity), and inhibition
includes a slow GABA-B component on projection neurons lasting hundreds of
milliseconds (Wilson and Laurent 2005). The proxy has a single 5 ms
inhibitory time constant. That is the next measured mismatch to declare, in
the same way as the others: a slow inhibitory component on GABAergic edges,
constants from those recordings, evaluated on the same three targets. No
run of it is scheduled by this finding.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-measured-transduction.json
```
