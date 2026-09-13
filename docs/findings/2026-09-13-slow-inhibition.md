# Slow inhibition: the first graded, odor-specific olfactory regime

September 13, 2026. The all-measured configuration with measured ORN onset
([finding](2026-09-13-measured-onset.md)) plus the measured slow (GABA-B)
share of inhibition on projection neurons, declared in the
[damping spec](../research/2026-09-13-damping-spec.md): every edge from a
consensus-GABA cell onto a class ALPN cell (28,789 edges) delivers 54 percent
of its weight through a 400 ms synaptic variable (Wilson and Laurent 2005,
doi:10.1523/JNEUROSCI.2070-05.2005: picrotoxin blocks 46 percent of the PN
GABA response, CGP54626 the rest; Figure 2C3 time course, graphical). Ten
antennal ORN types, measured transduction, source weight and signs, nothing
tuned to any outcome. No learning rule, body, encoder or observer participated.

Run: [20260913T201745615330Z-8bb93140](../../outputs/olfactory-route/20260913T201745615330Z-8bb93140/run.json), complete.

| Type | Driven cells | Sustained after offset | Cells active in final 500 ms | Whole-graph spikes, 100 to 200 ms | Kenyon cells, whole odor | Kenyon cells, last 500 ms | MBON11 L spikes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| ORN_D | 28 | yes | 26 | 18,290 | 105 (2.6%) | 5 | 47 |
| ORN_DA4m | 35 | yes | 19 | 26,962 | 282 (6.9%) | 3 | 38 |
| ORN_DL1 | 83 | no | 0 | 18,233 | 111 (2.7%) | 2 | 44 |
| ORN_DL5 | 43 | no | 0 | 253 | 12 (0.3%) | 0 | 0 |
| ORN_DM5 | 35 | no | 0 | 29,842 | 310 (7.6%) | 1 | 26 |
| ORN_VA1d | 132 | no | 0 | 25,364 | 174 (4.3%) | 3 | 42 |
| ORN_VA6 | 63 | no | 0 | 27,340 | 285 (7.0%) | 9 | 33 |
| ORN_VC5 | 31 | no | 0 | 172 | 2 (0.05%) | 0 | 0 |
| ORN_VM2 | 41 | no | 0 | 23,173 | 182 (4.5%) | 11 | 44 |
| ORN_VM6l | 14 | no | 0 | 31 | 0 | 0 | 0 |

Kenyon cell sets: no cell common to all responding odors; union 461 over the
whole odor. Comparator without slow inhibition (previous finding): 3,300 to
3,330 Kenyon cells per odor (81%), union 3,347.

## What this shows

- **The all-or-nothing onset is gone.** Odors now evoke between 0 and 310
  Kenyon cells, 0 to 7.6 percent, inside the published 5 to 10 percent for
  the stronger odors and below it for weaker ones. Two types that previously
  ignited the whole lobe (DL5, VC5) now evoke almost nothing, and the
  smallest type still evokes nothing. This is a graded regime.
- **Odor-specific.** No Kenyon cell is shared by all responding odors; each
  odor's set is its own.
- **Settling holds for eight of ten.** Two types leave 19 to 26 cells active
  a second after offset; the earlier lobe-wide sustained state is gone.
- **The response is now onset-weighted.** Kenyon cells fire in the first
  200 ms and almost none in the last 500 ms of the odor. Real Kenyon cell
  responses are also phasic, but whether this degree matches measurement is
  not established here.

## Interpretation

This is the first configuration that meets the olfactory targets declared
at the start of the calibration, with every parameter traced to a
measurement and none fitted to these outcomes. It becomes the declared
brain configuration for the next conditioning attempt: the learning probe
should be rerun on it with odor-world input, where the teacher neuron is
no longer driven by a self-sustaining loop. The remaining olfactory
questions, the small residual sets in two types and the phasic response
depth, are recorded, not fixed.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/build_damped_kernel.py
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_damped -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-measured-slow.json
```
