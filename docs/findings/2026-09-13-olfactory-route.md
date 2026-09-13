# Olfactory route: every ORN type ignites the retained proxy at its source weight

September 13, 2026. Follow-up to the [cue ignition finding](2026-09-13-cue-ignition.md).
The earlier cue pushed current into 32 hand-selected Kenyon cells and bypassed the
fly's own sparsening circuit. This probe uses the biological input door instead:
all retained olfactory receptor neurons (ORNs) of one glomerulus type, both sides
together, with no type chosen or excluded by hand. No learning rule, body,
encoder or observer participated.

## Source basis

The retained proxy is the Shiu et al. 2024 leaky integrate-and-fire model
(doi:10.1038/s41586-024-07763-9): rest and reset -52 mV, threshold -45 mV,
membrane 20 ms, synapse 5 ms, delay 1.8 ms, refractory 2.2 ms, and one free
parameter, 0.275 mV per synapse. Its authors drove sensory neurons with Poisson
input at 10 to 200 Hz for 1 s and reported at most 455 activated neurons at
200 Hz sugar input. They assigned dopamine, octopamine and serotonin neurons to
the excitatory class and tested the free parameter at plus or minus 30 percent.
In the fly, Kenyon cell odor responses are sparse, about 5 to 10 percent of
cells, maintained by APL feedback inhibition (Lin et al. 2014, Nature
Neuroscience; Prisco et al. 2021, eLife).

In the retained graph, modulator neurons carry about 1 percent of total
absolute synaptic weight (dopamine 0.5, octopamine 0.4, serotonin 0.1 percent);
acetylcholine carries 59 percent, GABA 21 percent, glutamate 17 percent. Signed
weight sums to +21.1 million excitatory and -13.0 million inhibitory units.
Reassigning modulator edges alone therefore cannot change the global regime.

## Frozen protocol

[Plan](../../benchmarks/olfactory-route.json). Fresh 166,700-neuron NativeBrain
per condition, 3,000 ms each: 500 ms silence, 1,000 ms stimulus, 1,500 ms
silence. Constant current 15 units, whose isolated-cell rate in this model is
68 Hz, inside the source's 10 to 200 Hz range. Sustained was defined before the
run as any whole-graph spike in the final 500 ms. Readouts recorded every 5 ms
for all 4,064 Kenyon cells, both APL, both MBON11 and both PPL101 cells.
Conditions: a silence control and all 53 ORN types present in the graph.

## Evidence

Run: [20260913T173209466586Z-04637294](../../outputs/olfactory-route/20260913T173209466586Z-04637294/run.json).
Status complete; source hashes unchanged.

| Result | Value |
| --- | ---: |
| ORN types tested | 53 |
| Types that ignited | 53 |
| Stimulated cells per type | 14 to 204 |
| Neurons active during stimulus | 17,300 to 18,200 |
| Neurons active in the final 500 ms | 16,000 to 16,400 |
| Kenyon cells responding during stimulus | 4,064 of 4,064, every type |
| APL spikes per side during stimulus | 369 to 393 |
| MBON11 spikes during stimulus, left / right | 311 to 335 / 326 to 351 |
| PPL101 spikes during stimulus, left / right | 298 to 321 / 298 to 320 |
| Silence control | 0 spikes throughout |

The ignited state is the same one the cue-ignition probe reached from Kenyon
cells: about 16,200 sustained neurons with the same superclass composition.
The smallest input tested, 14 ORN_VM6l cells at 68 Hz, was enough.

## Interpretation

At the source weight, the retained proxy has no olfactory operating regime.
The fly's own input door produces a 100 percent Kenyon cell response instead
of 5 to 10 percent, APL fires but does not contain it, and the state persists
indefinitely. This departs from the source model's own reported behavior
(hundreds of activated neurons after 1 s of sensory drive), so the proxy as
retained here differs in regime from the published one. Candidate reasons are
the different connectome (MaleCNS with optic lobes and VNC rather than
FlyWire central brain), the sign proxy that treats unclear and modulator-only
cells as excitatory, and the single-parameter weight scale. None was tested by
this probe.

The next declared step is a calibration of the source model's one free
parameter against olfactory sparseness, recorded separately in the
weight-scale plan. That calibration uses only olfactory regime and Kenyon
cell response fraction as targets. No conditioning outcome takes part.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_olfactory_route -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py
```

The all-type run took about 15 minutes; each ignited condition costs about
16 s of native time.
