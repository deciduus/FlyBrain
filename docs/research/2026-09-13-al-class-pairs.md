# Antennal-lobe class pairs: paired-recording measurements against the graph proxy

September 13, 2026. Audit table requested by the
[presynaptic-runs finding](../findings/2026-09-13-presynaptic-runs.md).
Model side: `outputs/al-class-pairs.txt` (retained graph; proxy 0.157 mV peak
per weight unit, 0.275 units per contact; "proxy mV" below is that table's
mean per-edge peak per presynaptic spike). Every DOI was resolved through
PubMed metadata in this session (PubMed attribution applies throughout);
full text was read from PMC where it exists; "graphical" marks values I
estimated from a PMC figure image downloaded and inspected here. Nothing was
simulated; no other file was changed.

Two citation corrections for earlier notes: Kazama and Wilson 2008 is
[10.1016/j.neuron.2008.02.030](https://doi.org/10.1016/j.neuron.2008.02.030)
(PMID 18466750, PMC2429849), and Seki et al. 2010 is
[10.1152/jn.00249.2010](https://doi.org/10.1152/jn.00249.2010) (PMID 20505124,
no PMC), not jn.00087.2010 as the damping spec says. Liu and Wilson 2013 is in
PNAS, not Nature Neuroscience.

## Sources

| Key | Paper (verified) | Preparation and method |
| --- | --- | --- |
| K08 | Kazama and Wilson 2008, Neuron 58:401-413, [10.1016/j.neuron.2008.02.030](https://doi.org/10.1016/j.neuron.2008.02.030), PMC2429849 | In vivo PN whole-cell; minimal antennal-nerve stimulation recruits one ORN axon |
| K09 | Kazama and Wilson 2009, Nat Neurosci 12:1136-1144, [10.1038/nn.2376](https://doi.org/10.1038/nn.2376), PMC2751859 | In vivo dual PN whole-cell, antennae removed; 500 ms current steps |
| Y10 | Yaksi and Wilson 2010, Neuron 67:1034-1047, [10.1016/j.neuron.2010.08.041](https://doi.org/10.1016/j.neuron.2010.08.041), PMC2954501 | In vivo dual whole-cell, antennae removed, about plus or minus 40 mV 500 ms steps, coupling coefficient = post/pre; Cd2+, mecamylamine, shakB2 |
| H10 | Huang et al. 2010, Neuron 67:1021-1033, [10.1016/j.neuron.2010.08.025](https://doi.org/10.1016/j.neuron.2010.08.025), PMID 20869598, no PMC | Dual whole-cell krasavietz eLN with PN, eLN, iLN; ORN nerve-stimulation latency. Figure values below are carried from the earlier record of the user-supplied PDF (damping spec) and were not re-read this session |
| L13 | Liu and Wilson 2013, PNAS 110:10294-10299, [10.1073/pnas.1220560110](https://doi.org/10.1073/pnas.1220560110), PMC3690841 | In vivo whole-cell; P2X2/ATP population activation of Glu-LNs (OK371) or GABA-LNs (NP3056); ex vivo paired recordings with about 500 ms depolarizing trains |
| N15 | Nagel, Hong and Wilson 2015, Nat Neurosci 18:56-65, [10.1038/nn.3895](https://doi.org/10.1038/nn.3895), PMC4289142 | In vivo; ChR2 in NP3056 LNs, PN voltage clamp |
| WL05 | Wilson and Laurent 2005, J Neurosci 25:9069-9079, [10.1523/JNEUROSCI.2070-05.2005](https://doi.org/10.1523/JNEUROSCI.2070-05.2005), PMC6725763 | In vivo; GABA iontophoresis, not paired |
| O08 | Olsen and Wilson 2008, Nature 452:956-960, [10.1038/nature06864](https://doi.org/10.1038/nature06864) | Presynaptic GABA-B on ORN terminals; see the [presynaptic note](2026-09-13-presynaptic-inhibition.md) |

## Pair-by-pair

Format: measurement; transmission mode; proxy per-spike peak and edges per
postsynaptic cell; ratio proxy / measured where a like-for-like number
exists. A 500 ms step "train" in the paired recordings is tens of spikes, so
a step plateau equals the unitary size if each PSP decays within one
interspike interval and bounds it from above if PSPs sum; both readings are
given where it matters.

**ORN to PN** (K08, text). Unitary EPSC 29.0 +/- 2.6 pA (n = 45) at 0.033 Hz,
uEPSP 6.19 +/- 0.45 mV (n = 23), two-phase decay; at 7 Hz the synapse
depresses about 40 percent (about 3.7 mV); N about 51 release sites, p 0.79,
q 1.05 pA. Chemical, nicotinic. Proxy 0.64 mV, 49 edges per PN. Ratio
0.10 (0.17 against the 7 Hz value). The proxy is too weak per edge here, not
too strong; the earlier calibration that found "0.30 versus 0.31 of
threshold" compared summed input, so the two statements concern different
quantities and should be reconciled before any per-edge rescaling.

**ORN to LN** (H10 abstract: eLNs receive monosynaptic ORN input by onset
latency; L13 and N15 show LNs are driven by ORN input but record no unitary
event). No unitary amplitude exists for ORN to eLN, ORN to iLN or ORN to
Glu-LN. Chemical (nicotinic) by inference. Proxy: ORN to iLN 0.29 mV, 352
edges per iLN; ORN to eLN 0.17 mV, 394 per eLN; ORN to LN(other) 0.26 mV,
281; ORN to LN(glu) 0.30 mV, 50. Unmeasured.

**PN to PN** (K09 Fig 7, graphical; Y10 Fig 6, graphical). Sister PNs in one
glomerulus (DM6, DA1) are always reciprocally coupled: coupling coefficient
about 0.034 for depolarizing steps, 0.013 hyperpolarizing; 100 uM Cd2+ cuts
the depolarizing coefficient to about 0.016 and leaves hyperpolarizing
unchanged, so the chemical part is about 0.018, that is about 0.7 mV at the
soma during a 40 mV step carrying a spike train; abolished in shakB2. Y10 Fig
6C: DA1 sister PNs about 0.018 depolarizing, 0.008 hyperpolarizing.
Heterotypic PN pairs: "negligible" (K09 Fig 7b, responses about 0 to 0.2 mV
for 60 mV steps). Mixed electrical plus chemical (Cd-sensitive; transmitter
not identified, PNs are cholinergic). Proxy 0.22 mV per spike, 34 PN to PN
edges per PN. Ratio: per train, chemical plateau about 0.7 mV against a
proxy that would sit near its per-spike value at 50 Hz, ratio about 0.3; per
spike unresolved. The discrepancy is in fan-in, not amplitude: physiology
finds coupling only among the 3 to 7 sister PNs of one glomerulus, whereas
the graph gives each PN 34 PN partners; the PN to PN resting drive (380,000
units per 200 ms) rests on edges the recordings call negligible unless they
are intra-glomerular. Whether the 23,552 edges are mostly sister pairs is
checkable from the annotation and was not checked here.

**PN to eLN** (Y10 Fig 4F, graphical; H10 text). Coupling coefficient about
0.033 control, about 0.006 in Cd2+, hyperpolarizing about 0.006; shakB2
removes only the hyperpolarizing part. So chemical about 0.027 of a 40 mV
train, about 1 mV plateau at the soma; H10 gives about 0.6 mV for a 100 ms
burst. Mixed, predominantly cholinergic; connection probability 100 percent
(Y10). Proxy 0.72 mV per spike, 105 edges per eLN. Ratio about 1 per burst,
5 to 8 per spike if the burst held several spikes (H10, as already applied
at 0.55 units). Graphical.

**PN to iLN** (L13 Fig 6B, graphical). 8 of 10 GABA-LN with PN pairs showed a
PN to GABA-LN EPSP, mecamylamine-blocked, about 1 to 1.5 mV plateau over a
500 ms train (0.5 mV scale bar). Y10 text: iLNs receive PN excitation. No
single-spike value; WL05 and N15 give none. Chemical, nicotinic. Proxy 0.59
mV per spike, 69 edges per iLN. Ratio about 0.5 per train; per spike
unresolved, but the proxy is unlikely to be more than 2 to 3 times too
strong if EPSPs last 20 to 50 ms.

**eLN to PN** (Y10 Fig 4C, graphical; H10). Coupling coefficient about 0.012
depolarizing (0.016 in Cd2+, so no chemical part), about 0.003
hyperpolarizing, zero in shakB2; mecamylamine no effect. H10 reported about
0.9 mV per 100 ms train. Electrical, "largely if not purely". Proxy 0.43 mV
chemical per spike, 32 edges per PN. Ratio: measured chemical component about
0, so the proxy's chemical weight is unsupported; as an electrical spikelet,
a 40 mV eLN spike times 0.012 is about 0.5 mV, which the 3.8-unit kick
already encodes. Graphical.

**eLN to eLN** (H10 Fig 4, carried over). 100 ms step 1.4 to 2.6 mV in ten
pairs, coupling about 0.025 both signs, spike-triggered average 0.5 to 1.2
mV beginning before the spike (electrical). Proxy 1.61 mV, 47 edges per
eLN. Ratio 1.3 to 3. Not re-verified this session (no PMC copy).

**eLN to iLN** (Y10 Fig 5C, graphical). Depolarizing coefficient about 0.020
control, about 0.003 in Cd2+ and after mecamylamine; hyperpolarizing about
0.002 to 0.003; all gone in shakB2. So chemical about 0.017 of a 40 mV train,
about 0.7 mV plateau. Text: "some of these connections were relatively
strong" and eLN to iLN synapses are "stronger than their synapses onto
PNs". Mixed, largely cholinergic. Proxy 0.88 mV per spike, 40 edges per iLN.
Ratio about 1.3 per train if EPSPs decay within an interspike interval, up to
about 3 to 4 if they sum; per spike unresolved. H10 found eLN with iLN pairs
rare, Y10 found them often; the two lines label different LN sets.

**iLN to eLN** (Y10 Fig 5F, graphical; L13 Fig 6F). Y10: mean coefficient
about 0 for both signs, with individual pairs showing weak electrical
transfer or a strong GABA hyperpolarization (example trace about 1 mV). L13:
GABA-LN to Glu-LN 12 of 52 pairs, about 1 mV, picrotoxin-blocked (GABA-A).
Chemical GABA-A plus weak electrical. Proxy -0.70 mV per spike, 27 edges
per eLN. Ratio about 0.7 per train where a connection exists, but the mean
over pairs is near zero, so the proxy's uniform 27 edges per eLN overstate
the population by an unmeasured factor.

**iLN to PN** (L13 Fig 6A, graphical; N15 Fig 6; WL05 Fig 2; O08). L13: 7 of
10 GABA-LN with PN pairs showed an IPSP, about 1 mV over a 500 ms train,
blocked by CGP54626 50 uM, that is GABA-B at the single-LN level; slow (peak
after the train). N15: ChR2 drive of NP3056 LNs at about 50 Hz reduced the
mean PN inward current by about 10 pA over about 300 ms, with spontaneous
EPSC amplitude and frequency falling (presynaptic locus), rise fitted by an
alpha function, tau about 25 ms. WL05: GABA puff, 46 percent picrotoxin-
sensitive, remainder CGP-sensitive, about 6 mV total. L13 Fig 4: population
GABA-LN activation hyperpolarizes PNs about 7.5 mV, spiking paused about 2
s. Chemical, GABA-A fast plus GABA-B slow, with the larger presynaptic
effect on ORN terminals. Proxy -0.45 mV per spike fast conductance, 19 edges
per PN. Ratio about 0.5 per train in size but the wrong mechanism: the
single-pair IPSP is GABA-B and slow, and most inhibition of PNs acts on ORN
release, which the divisive factor already carries.

**iLN to iLN** (L13 Fig 5E-H, graphical). Population GABA-LN activation
hyperpolarizes non-stimulated GABA-LNs about 17 mV for about 2 s, blocked by
picrotoxin 100 uM plus CGP (CGP acting indirectly; GABA-LNs lack GABA-B
conductances per WL05). No single-pair iLN to iLN measurement found. Chemical
GABA-A. Proxy -0.67 mV per spike, 22 edges per iLN. Unmeasured at the unitary
level.

**Glutamatergic LN outputs** (L13). Glu-LN to PN: 0 connections in 65 pairs;
population activation hyperpolarizes PNs about 3 mV (Fig 4E, graphical),
picrotoxin-blocked; GluCl knockdown in PNs disinhibits odor responses. Glu-LN
to GABA-LN: 4 of 54 pairs, about 1.5 mV over a train (Fig 6E, graphical);
population about 19 mV (Fig 5D). PN to Glu-LN: 2 of 61 pairs. Chemical, GluCl
chloride, spatially diffuse (VGlut between glomeruli). Proxy: LN(glu) to PN
-0.35 mV, 5 edges per PN; LN(glu) to iLN -0.21, 8 per iLN; LN(glu) to eLN
-0.22, 16 per eLN; PN to LN(glu) 0.13, 27 per Glu-LN. Ratio: single-pair
Glu-LN to PN measured 0 against proxy -0.35 (unsupported as a unitary
synapse; supportable only as pooled slow inhibition); Glu-LN to iLN about
0.15 to 0.3 per train.

**Not measured anywhere found**: LN(other) in every direction; ORN to ORN
(70,494 edges, 0.11 mV; no physiology, likely axo-axonic annotation); LN to
ORN (the graph carries iLN to ORN 25,848 edges at -0.19 mV and eLN to ORN
33,112 at 0.09; the measured counterpart is presynaptic GABA-B gain control,
O08, not a postsynaptic potential); PN to ORN; PN to LN(other).

## Ranked departures of the proxy from measurement

1. eLN to PN: measured chemical component about zero (Cd, mecamylamine no
   effect; shakB2 abolishes); proxy 0.43 mV chemical on 21,985 edges. Already
   zeroed by rule.
2. Glu-LN to PN: 0 of 65 pairs; proxy -0.35 mV on 3,608 edges as unitary
   synapses.
3. PN to PN fan-in: coupling exists only among sister PNs; proxy gives 34 PN
   partners per PN. Amplitude ratio per train about 0.3, so the issue is
   which edges, not their size.
4. PN to eLN: 5 to 8 times too strong per spike (H10), about 1 per burst.
   Already applied.
5. iLN to PN: size ratio about 0.5 per train but mechanism wrong (single-pair
   IPSP is GABA-B and slow; most effect presynaptic).
6. eLN to eLN: 1.3 to 3 times too strong, and the measured part is largely
   electrical.
7. eLN to iLN: 1.3 (no summation) to about 4 (full summation) per train;
   unresolved per spike. Graphical.
8. iLN to eLN: mean coefficient about zero across pairs; proxy uniform.
9. ORN to PN: proxy 0.10 to 0.17 of measured per edge; direction opposite to
   every other pair.

## Pairs with no unitary measurement, by resting drive share

Ordered by the model's resting drive (finding: PN to PN 380,000 and eLN to
iLN 1.1 million units per 200 ms are the current drivers; the rest by
summed weight, `sum_w`, as the only available proxy for share).

1. eLN to iLN: step coefficient only (Y10); per-spike unresolved. 92,943
   contacts, sum_w 25,559.
2. PN to PN heterotypic: measured negligible; sister-PN coupling measured
   only as a step coefficient. 140,285 contacts, sum_w 33,099.
3. ORN to iLN: no amplitude. 271,569 contacts, sum_w 74,681.
4. ORN to eLN: latency only (H10). 212,881 contacts, sum_w 58,542.
5. ORN to ORN: none. 184,577 contacts, sum_w 50,759.
6. PN to iLN: train only (L13). 110,500 contacts, sum_w 29,733.
7. iLN to ORN and eLN to ORN: no postsynaptic measurement; only presynaptic
   gain control. 116,176 and 68,296 contacts.
8. iLN to iLN: population only (L13). 38,812 contacts.
9. LN(other) in all directions, PN to LN(other), PN to LN(glu): none.

Unresolved: a per-spike unitary value for any LN-involving chemical
connection (all paired data are 100 to 500 ms steps); whether the graph's PN
to PN edges are intra-glomerular; H10 figure values, which rest on the
earlier PDF reading and were not re-inspected.

## Coordinator note on ORN-to-PN

The table above compares the proxy's mean over all 33,821 ORN-to-PN edges
(0.64 mV per spike) with the measured 6.19 mV unitary EPSP. The earlier
check in docs/findings/2026-09-13-ignition-origin.md compared only the
edges of the recorded glomeruli (DL5, DM4, DM6, VM2, VM7, VA2: mean 13.46
units, 2.12 mV) and expressed both sides as a fraction of the rest-to-threshold
distance (proxy 7 units, fly about 20 mV), giving 0.30 versus 0.31. The two
statements are consistent: the all-edge mean is pulled down by weak
cross-glomerular contacts, and raw millivolts must be scaled by the threshold
distance before comparison. No rescaling of ORN-to-PN is warranted.

Citation corrections applied across docs on September 13, 2026: Seki et al.
2010 is doi:10.1152/jn.00249.2010 (an earlier spec entry gave a wrong
suffix); Kazama and Wilson 2008 is doi:10.1016/j.neuron.2008.02.030.
