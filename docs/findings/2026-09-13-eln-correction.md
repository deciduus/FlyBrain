# eLN correction: the Kenyon cell code appears, the excitatory local neuron loop remains

September 13, 2026. Evaluation of the
[measured pathway correction](../research/2026-09-13-damping-spec.md) (addendum):
chemical weight zero on the 21,985 edges (59,540 units) from class ALLN cells
with consensus acetylcholine onto class ALPN cells, per Yaksi and Wilson 2010.
Three runs, all on the eleven rule-selected ORN types with the unchanged
olfactory-route protocol. No learning rule, body, encoder or observer participated.

| Run | Depression | Sustained after offset | Neurons active during odor | KC responders during odor | KC responders, last 500 ms of odor | KC shared by all odors / union | MBON11 L spikes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [eLN, no depression](../../outputs/olfactory-route/20260913T181955113230Z-86798c45/run.json) | none | 11 of 11, about 8,400 cells | 9,500 to 10,500 | 249 to 319 (6.1 to 7.8%) | 240 to 301 | 137 / 806 | 115 to 139 |
| [eLN + fast depression](../../outputs/olfactory-route/20260913T181935456911Z-ebac192d/run.json) | 0.77 / 1,006 ms | 0 of 11 | 1,200 to 4,300 | 0 to 4 | 0 | 0 / 5 | 0 to 2 |
| [eLN + slow depression](../../outputs/olfactory-route/20260913T182208000000Z-ee0f5ad6/run.json) | 0.91 / 629 ms | 11 of 11, 150 to 1,200 cells | 2,500 to 6,000 | 4 to 13 | 0 | 3 / 26 | 2 to 8 |

Comparators without the eLN rule: source model, 100 percent Kenyon cells;
depression alone, 78 percent in a 120 ms burst then none.

## What changed

With the eLN-to-PN chemical pathway removed and no depression, the opening
burst is gone in the sense that matters: the Kenyon cell response falls from
100 percent to 6 to 8 percent, inside the published 5 to 10 percent range,
and it is partly odor-specific (137 cells common to all eleven odors, 806 in
the union, 240 to 320 per odor). MBON11 and PPL101 respond. This is the first
configuration in which the mushroom body input looks like the measured one.

The graph still does not settle. The sustained set (about 8,400 cells across
central brain, ventral cord and optic lobe) is driven by the same 30 lLN1_bc
and lLN2T cells firing at about 320 Hz, now through their remaining outputs:
onto other local neurons and onward. The proxy lets a cell fire at up to
450 Hz indefinitely; nothing in it limits sustained rate.

Universal depression at either fitted constant removes or shrinks the
sustained state but also silences the Kenyon cells, because the same
depression applies to the ORN-to-PN and PN-to-KC relay. Nagel and Wilson
reported that a single-component depression model over-attenuates their own
synapse; here it over-attenuates the relay to the mushroom body as well.

## Interpretation

Two measured facts now hold in the proxy: the input synapse gain and the
non-chemical lateral excitation. What remains unphysiological is the
sustained 320 Hz firing of the excitatory local neuron cluster through its
own recurrent chemical edges. Uniform depression is the wrong tool for it,
because it punishes every relay equally. The mechanism the spec reserved for
this, spike-frequency adaptation (stage 2), acts on exactly this quantity,
sustained firing rate, and leaves single transmitted spikes untouched. It
requires a Drosophila-sourced constant before it runs. The alternative,
treating eLN-to-eLN transmission as electrical too, has weaker support:
Huang et al. 2010 found reciprocal eLN connections but did not separate
their chemical and electrical parts as cleanly as for eLN-to-PN.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-eln-nodamping.json
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-eln.json
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-eln-slow.json
```
