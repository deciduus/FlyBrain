# Measured antennal lobe: the graph settles after every odor; the onset burst remains

September 13, 2026. Four runs that put every retrieved antennal-lobe measurement
into the proxy at once, declared in the
[damping spec](../research/2026-09-13-damping-spec.md) addenda. Eleven
rule-selected ORN types, unchanged olfactory-route protocol, source weight and
signs. No learning rule, body, encoder or observer participated.

Measured inputs (sources verified by DOI; figure values are graphical estimates):
eLN-to-PN spikelet 0.6 mV (Yaksi 2010 Fig. 4C, 3.8 units); eLN-to-eLN spikelet
0.8 mV (Huang 2010 Fig. 4F, 5.1 units); subthreshold coupling ratios 0.012
PN-from-eLN, 0.006 eLN-from-PN, 0.025 eLN-eLN (both papers, Fig. 4), modeled
as current c(v_partner - v_self) per connected pair in the
[damped kernel](../../flybrain/native/kernel_damped.cpp), which also makes the
coupling an electrical load; adaptation fitted to the coupled eLNs' own step
response (Huang 2010 Fig. 1A/1C: about 65 Hz onset, about 10 spikes in
150 ms, then about 7 Hz), tau 1,400 ms, b 0.5, applied to every neuron.

| Run | Spikelets | Gap coupling | Adaptation | Sustained | Neurons active in final 500 ms | KC responders, whole odor | KC responders, last 500 ms of odor | KC shared / union, last 500 ms | Local neurons after offset |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [kicks only](../../outputs/olfactory-route/20260913T192456584047Z-e4cbac3d/run.json) | 3.8 / 5.1 | none | Seki b 0.23, 500 ms | 11 of 11 | 12,900 to 15,500 | 3,353 to 3,371 (83%) | 1,565 to 1,608 | 1,540 / 1,673 | 413 at 144 Hz |
| [kicks, eLN-eLN zero](../../outputs/olfactory-route/20260913T192745554942Z-0241e561/run.json) | 3.8 / 0 | none | same | 11 of 11 | 10,700 to 13,400 | 2,182 to 2,895 | 909 to 1,564 | 866 / 1,653 | 365 at 116 Hz |
| [kicks + gap load](../../outputs/olfactory-route/20260913T193442966561Z-77d10ae8/run.json) | 3.8 / 5.1 | measured | same | 11 of 11 | 12,900 to 15,000 | 3,351 to 3,365 | 1,556 to 1,723 | 1,527 / 1,787 | 412 at 143 Hz |
| [kicks + gap + eLN-fitted adaptation](../../outputs/olfactory-route/20260913T194026103473Z-f32e608f/run.json) | 3.8 / 5.1 | measured | Huang b 0.5, 1,400 ms | **0 of 11** | **0** | 3,304 to 3,342 (82%) | 109 to 163 (2.7 to 4.0%) | 60 / 243 | 0 |

In the last run, whole-graph spikes per 100 ms during the odor fall from about
50,000 at onset to 17,000 to 19,000 at the end, and the graph is silent within
200 ms of odor offset in every condition. MBON11 and PPL101 fire 74 to 86 spikes
during the odor.

## What this shows

- The electrical load term made no difference (rows 1 and 3 identical): in a
  synchronized ignited state every coupled cell is depolarized together, so
  there is no voltage difference to leak across. Gap junctions cannot stop a
  loop they are inside of. The kernel term is kept because it is measured, and
  it matters when partners are at rest.
- Adaptation fitted to the coupled cells' own recorded pattern ends the
  self-sustaining state. This is the first configuration in which the graph
  returns to silence after every odor, with every measured value in place and
  nothing tuned to the outcome.
- The onset burst is unchanged: 82 percent of Kenyon cells fire in the first
  200 ms of every odor, regardless of which ORN type is driven. Adaptation
  acts after spikes and cannot prevent it. By the last 500 ms of the odor the
  Kenyon cell response is 2.7 to 4.0 percent and partly odor-specific (60 cells
  common to all eleven odors out of 243 in the union), just under the published
  5 to 10 percent.

## Interpretation

Three of the four targets now hold in steady state: settling, a sparse late
response, odor-specific sets. The onset transient is the remaining
discrepancy, and it sits in the first 50 ms, before any activity-dependent
mechanism can act. In the fly the onset is sparse because ORN input is
filtered before it reaches the lobe (ORN spike-rate dynamics with transient
and adapting components, Nagel and Wilson 2011) and because the
first-synapse depression is strongest at onset (Kazama and Wilson 2008). The
present probe drives ORNs with a constant current that starts at full
strength in one 5 ms bin, which no odor delivery produces. The next declared
step is therefore on the input side, not the network: an odor onset with the
measured ORN transduction dynamics, which the odor-world work now provides a
place for. No further network mechanism is added by this finding.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/build_damped_kernel.py
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_damped -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-measured-gap-adapt.json
```
