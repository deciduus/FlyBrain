# Damping stage 2: adaptation at measured strength keeps the odor code but not silence

September 13, 2026. Evaluation of the stage 2 declaration in the
[damping spec](../research/2026-09-13-damping-spec.md): universal
spike-frequency adaptation, time constant 500 ms, increment fitted to Seki et
al. 2010 Table 1 by [scripts/fit_adaptation.py](../../scripts/fit_adaptation.py),
with the eLN-to-PN rule and no depression. Eleven rule-selected ORN types,
unchanged olfactory-route protocol. No learning rule, body, encoder or
observer participated.

| Run | Adaptation b | Sign | Sustained after offset | Neurons active in final 500 ms | KC responders during odor | KC responders, last 500 ms of odor | KC shared / union (whole odor) | MBON11 L spikes |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [eLN, no adaptation](../../outputs/olfactory-route/20260913T181955113230Z-86798c45/run.json) | 0 | source | 11 of 11 | 8,200 to 8,700 | 249 to 319 (6.1 to 7.8%) | 240 to 301 | 137 / 806 | 115 to 139 |
| [adapt-low](../../outputs/olfactory-route/20260913T183421231629Z-9bfb480d/run.json) | 0.230 | source | 11 of 11 | 7,500 to 8,800 | 229 to 294 (5.6 to 7.2%) | 189 to 250 | 134 / 746 | 85 to 110 |
| [adapt-mean](../../outputs/olfactory-route/20260913T183542152647Z-8c7afcc9/run.json) | 1.256 | source | 11 of 11 | 1,100 to 8,400, fluctuating | 103 to 175 (2.5 to 4.3%) | 6 to 60 | 66 / 377 | 9 to 23 |
| [adapt-low + ambiguous -1](../../outputs/olfactory-route/20260913T183731762578Z-4c4f40b9/run.json) | 0.230 | ambiguous -1 | 10 of 11 | 1,800 to 3,200 | 0 to 25 (under 0.7%) | 0 to 3 | 0 / 41 | 0 |

Sustained state under adapt-low, ORN_DM5, final 500 ms: 7,765 cells, median
6 Hz, mean 19 Hz, 99th percentile 224 Hz. By class: 349 of 420 antennal-lobe
local neurons at a mean 129 Hz, with every lLN1_bc cell at 282 to 290 Hz;
175 of 686 projection neurons at 41 Hz; 917 of 2,950 central complex cells at
17 Hz; 88 of 4,064 Kenyon cells at 6.5 Hz; 31 of 97 MBONs at 13 Hz.

## Interpretation

Targets 2 and 3 hold under adaptation fitted to the least adapting measured
class: Kenyon cell responders 5.6 to 7.2 percent, with 134 cells common to
all eleven odors out of 746 in the union. Target 1 still fails. The engine
is unchanged: the cholinergic local neuron cluster, now driving itself and
the rest of the lobe through its remaining outputs at 130 to 290 Hz.
Adaptation fitted at 30 Hz drive is too weak to hold cells receiving this
much recurrent input, and the stronger fit (n-weighted mean) degrades the
Kenyon cell code before it stops the cluster. Turning the unclear-transmitter
cells inhibitory removes the code entirely.

The remaining measured facts that the proxy still contradicts are, in the
same cluster: the recorded firing range of these cells, 10 to 60 Hz under
direct current (Seki 2010), against 130 to 290 Hz here; and reciprocal
eLN-to-eLN transmission that Huang et al. 2010 found to involve gap junctions
as well as cholinergic synapses, modeled here as fast chemical events with
full contact weight. No further option already declared in the spec remains
untested. The next hypothesis must be declared before it runs; candidates
are recorded in the sprint status. The adapt-low configuration is kept as
the current best olfactory comparator: it is the first with a measured-range,
odor-specific mushroom body input.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/fit_adaptation.py
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-adapt-low.json
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-adapt-mean.json
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-adapt-low-ambiguous.json
```
