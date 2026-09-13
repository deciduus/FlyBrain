# The excitatory local neuron cluster is a closed loop

September 13, 2026. Two runs after [stage 2](2026-09-13-damping-stage2.md), both
with the eLN-to-PN rule and Seki-fitted adaptation (b = 0.230, 500 ms), plus a
literature prior applied to one class: the 29,103 outgoing edges of antennal-lobe
local neurons with no single fast transmitter prediction carry sign -1
(Okada et al. 2009 and Seki et al. 2010: AL local neurons are predominantly
GABAergic, then glutamatergic). No learning rule, body, encoder or observer
participated.

Measured values read from Yaksi and Wilson 2010 Figure 4C (PubMed Central,
doi:10.1016/j.neuron.2010.08.041): eLN-to-PN coupling coefficient about 0.012
for depolarization and 0.003 for hyperpolarization in controls, near zero in
shakB2; Figure 4F, PN-to-eLN, about 0.033 and mostly cadmium-sensitive. A
50 mV eLN spike therefore moves a PN by about 0.6 mV, which in this proxy is a
weight of 3.8 units (peak 0.157 per unit). The source graph's eLN-to-PN edges
average 2.71 units, or 0.43 mV: the unitary size was never far from the
measurement. What differs is the eLN firing rate.

| Run | eLN-to-PN weight | Sustained | Neurons active in final 500 ms | Local neurons active in final 500 ms, mean rate | PNs active in final 500 ms | KC responders during odor | KC shared / union |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [LN prior, eLN-to-PN zero](../../outputs/olfactory-route/20260913T185412923415Z-5e78833c/run.json) | 0 | 10 of 11 | 6,500 to 9,000 | 191 to 207 at 109 to 115 Hz | 0 to 6 of 686 | 18 to 99 (0.4 to 2.4%) | 0 / 169 |
| [LN prior, eLN-to-PN 3.8](../../outputs/olfactory-route/20260913T185515823077Z-7dcc7ace/run.json) | 3.8 | 10 of 11 | 9,300 to 10,300 | 280 to 285 at 119 to 121 Hz | 602 to 604 of 686 | 418 to 499 (10 to 12%) | 0 / 669 |

ORN_DM5 settled in both runs: 64 active cells, no spread. It is the one type
whose ORNs did not reach the cluster.

## What this shows

With the projection neurons silent (first run: 0 to 6 PNs active after
offset), 200 local neurons still fire at 110 Hz a full second after input
ends. The cluster sustains itself with no projection neuron input at all.
In the source graph the 137 cholinergic local neurons make 6,391 edges onto
each other, mean weight 10.25 units (1.6 mV per spike), 478 units of input
per cell from the others, against 34 units of inhibitory local neuron input
per cell. About five coincident partner spikes cross threshold. That is a
closed excitatory loop, and it is the last self-sustaining structure found.

Restoring the measured eLN-to-PN coupling re-drives every projection neuron
from that loop, and the Kenyon cell response rises to 10 to 12 percent with
heavy overlap between odors.

## Interpretation

The proxy's remaining contradiction with measurement is inside the cluster:
recorded local neurons fire at 10 to 60 Hz under direct current (Seki 2010),
and eLN-to-eLN reciprocal transmission involves gap junctions as well as
cholinergic synapses (Huang et al. 2010). Two sourced routes remain, and
neither can be declared from data already in hand:

1. Obtain Huang et al. 2010 (Neuron 67:1021-1033) for the eLN-to-eLN
   mechanism and amplitude, and apply the same treatment as eLN-to-PN.
2. Refit adaptation to the full initial-versus-steady-state frequency curves
   in Seki 2010 Figure 2 (A4, B4, D4), not to the single ratio; the ratio
   fit at 30 Hz under-constrains behavior under strong drive.

Both are recorded in the sprint status. No further run is scheduled by this
finding.
