# Damping stage 1: universal depression ends the runaway but does not create an odor code

September 13, 2026. Evaluation of stage 1 of the
[declared damping mechanism](../research/2026-09-13-damping-spec.md): short-term
synaptic depression on every synapse, factor 0.77 per delivered spike and
1,006 ms recovery, the Nagel and Wilson 2014 fast-component fit
(doi:10.1038/nn.3895). No learning rule, body, encoder or observer participated.

## Implementation checks

The damped kernel ([source](../../flybrain/native/kernel_damped.cpp)) is the
pinned DOOMFLY kernel plus the two declared terms; adaptation was left inert
(b = 0). Built with the same compiler and flags as the pinned binary, bound to
its source hash. With factor 1 and b = 0 it reproduced the pinned kernel on the
full graph exactly: every 5 ms spike-count vector and all twelve state arrays,
clocks and totals matched ([test](../../tests/test_damped.py)).

## Frozen protocol

[Plan](../../benchmarks/olfactory-route-damped.json). Same olfactory-route
protocol as before: eleven rule-selected ORN types, constant current 15
(68 Hz isolated-cell rate) for 1,000 ms, 500 ms before and 1,500 ms after,
source weight, source signs. Targets declared in the spec: no sustained
activity 1 s after offset; 5 to 10 percent Kenyon cell responders; responder
sets that differ between odors.

## Evidence

Run: [20260913T181021642790Z-49bab55b](../../outputs/olfactory-route/20260913T181021642790Z-49bab55b/run.json).
Complete; source hashes unchanged.

| Measure | Value over 11 types |
| --- | ---: |
| Sustained after offset | 0 of 11 |
| Neurons active in final 500 ms | 0 |
| Neurons active during the odor | 8,950 to 10,100 |
| Kenyon cells active at any time during the odor | 3,146 to 3,188 (77 to 78%) |
| Kenyon cells shared by all 11 odors | 3,144 |
| Kenyon cells active in the last 500 ms of the odor | 0 |
| Whole-graph spikes, first 100 ms of odor | 23,700 to 25,600 |
| Whole-graph spikes, each later 100 ms of odor | 110 to 940, all from the driven ORNs |
| APL / MBON11 / PPL101 spikes during the odor, left | 25 to 30 / 17 to 19 / 16 to 18, all inside the first 120 ms |

Time course for ORN_DM5, 5 ms bins from odor onset: whole-graph spikes 0, 0,
35, 11, 23, 374, 715, 1,199, 1,465, 2,042, 2,548, 2,527, 2,510, 2,253, 1,978,
1,706, 1,529, 1,253, 995, 588, 339, 164, then under 160. Kenyon cells first
spike in bin 7 (35 ms) and over 1,000 new cells per bin are recruited in bins
11 to 17. By 120 ms the burst is over and only the driven ORNs spike.

## Interpretation

Target 1 is met: the graph no longer holds a self-sustaining state, and the
antennal-lobe loop dies within 120 ms. Targets 2 and 3 fail, for two reasons
that the time course separates.

1. **The loop gain exceeds one before any damping acts.** Within 50 ms of
   odor onset, before depression has accumulated, activity grows tenfold per
   25 ms and recruits three quarters of all Kenyon cells regardless of odor.
   Depression only ends this burst; it cannot prevent it, because it acts
   after spikes. The burst is the same ignition seen before, cut short.
2. **Published fast-component depression over-attenuates steady transmission.**
   At 68 Hz the resource settles near 6 percent, so after the burst nothing
   downstream of the driven ORNs fires. Nagel and Wilson reported exactly this
   for a single-component model of their own synapse: it predicts attenuation
   after a few hundred milliseconds, while real PNs keep responding. They
   attributed the sustained response to a slower second current component and
   to dynamic presynaptic inhibition.

Stage 2 of the spec, spike-frequency adaptation, also acts only after spikes
and so cannot address reason 1 either; it is not run. The remaining
discrepancy is the initial gain. In this proxy a delivered weight w produces a
peak depolarization of about 0.157 w; the spike threshold is 7 above rest. For
the DM1 and DL5 glomeruli the graph's single ORN-to-PN edges average 25 and
22 units (peak 3.9 and 3.5 mV), with maxima of 56 and 42 units (8.7 and
6.5 mV), and each PN sums 42 to 72 such inputs. Whether those unitary sizes
match paired-recording measurements of the same synapse is the next check,
because the source model's one free parameter was fitted to a behavior in a
different connectome, not to measured unitary events in this one.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/build_damped_kernel.py
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_damped -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-damped.json
```
