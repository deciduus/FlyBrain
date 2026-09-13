# Measured structure of antennal-lobe inhibition: presynaptic GABA-B gain control

September 13, 2026. Companion to the
[rest-inhibition finding](../findings/2026-09-13-rest-inhibition.md), where a
postsynaptic slow-GABA conductance on projection neurons (PNs) at resting
local-neuron (LN) rates becomes a 40 to 65 times leak shunt. Every DOI below
was resolved through PubMed metadata in this session (PubMed attribution
applies throughout); full text was read from PMC; "graphical" marks values I
estimated from a downloaded PMC figure image. Nothing was simulated.

## 1. Olsen and Wilson 2008, Nature 452:956-960

Verified: PMID 18344978, PMC2824883,
[10.1038/nature06864](https://doi.org/10.1038/nature06864). In vivo
whole-cell PN recordings; CGP54626 50 uM, picrotoxin 5 uM in the perfusate;
odor pulses 500 ms.

- Locus. With VM7 ORNs silenced (palps removed) every one of 20 odors
  depolarized VM7 PNs; with the same ORNs spontaneously active (about
  10 spikes/s, palps shielded) every odor hyperpolarized them by suppressing
  spontaneous EPSPs. Conclusion in the text: "a substantial component of
  lateral inhibition acts at a presynaptic locus", with an additional
  postsynaptic component (Supplementary Fig 5, not retrieved) and off-inhibition
  attributed to lateral postsynaptic inhibition. No numerical pre/post split is
  reported.
- Scaling. Lateral inhibition of VM7 correlated with summed antennal ORN
  spiking across odors (n = 14, r2 = 0.73) and with disinhibition after
  antennal removal (n = 20, r2 = 0.65).
- Magnitude and time course (Fig 3c, graphical, contralateral odor while
  ipsilateral nerve stimulation evokes EPSCs, 1 s odor): control EPSC fell to
  about 25 percent of baseline by 250 ms, stayed at 30 to 40 percent through
  the 1 s odor, recovered to about 75 percent by 2 s. Picrotoxin alone: no
  change. CGP alone: minimum about 50 percent at 250 ms, then 75 to 80 percent
  for the rest of the odor, back to baseline by 1.5 s. CGP plus picrotoxin:
  about 95 to 100 percent throughout. GABA iontophoresis (Fig 3f, graphical):
  control EPSC to about 8 percent at 400 ms, half-recovered at 1.2 s, 75 percent
  at 2 s; CGP alone reached 12 percent at 400 ms but recovered by 1 s; both
  blockers left EPSCs at about 80 percent. Reading: GABA-A and GABA-B each
  suffice for the first 300 to 500 ms; the phase after about 600 ms is GABA-B
  only, lasting roughly 1.5 to 2 s after release.
- Presynaptic proof. Pertussis toxin in ORNs (Or83b-Gal4) makes the inhibition CGP-insensitive and fully
  picrotoxin-sensitive, so the GABA-B action on ORN-PN EPSCs is "at a purely
  presynaptic locus" (Fig 4).
- Fig 5b (graphical, VM7 PN, pentyl acetate, antennae intact): control about
  0 spikes/s, picrotoxin about 3, CGP about 5, both about 75, versus antennae
  removed about 55. Either receptor alone carries essentially all of the
  lateral suppression; only dual blockade releases it.

## 2. Root et al. 2008, Neuron 59:311-321

Verified: PMID 18667158, PMC2539065,
[10.1016/j.neuron.2008.07.003](https://doi.org/10.1016/j.neuron.2008.07.003).
Isolated brain with nerves attached (ex vivo), two-photon GCaMP or
synaptopHluorin (spH), olfactory-nerve stimulation 100 Hz, 1 ms, 10 V, 45 to
80 pulses; odor 2 s; CGP54626 25 uM, SKF97541 20 uM.

- Localization. GABA-B-R2 immunoreactivity and a GABABR2-Gal4 reporter in the
  antennal lobe are "mostly distributed on ORN axonal terminals": appendage
  removal three days earlier eliminates most staining; Or83b RNAi cuts
  antennal-lobe GABABR2 signal by 40 percent; residual staining is attributed to
  a population of LNs. Gr21a (CO2, glomerulus V) ORNs show no reporter signal.
- Magnitude (Fig 3, graphical bar heights, integrated dF/F): presynaptic
  calcium 68 in saline, 27 with SKF97541 (60 percent suppression), 20 with
  GABA 20 uM (70 percent), 40 with GABA plus picrotoxin, 85 with GABA plus CGP
  (no suppression). spH release 10 in saline, 3 with SKF (70 percent
  suppression), 14 with CGP (about 40 percent increase, so a tonic or
  stimulus-evoked GABA-B brake exists in this preparation). Capsaicin
  activation of GH298 LNs (VR1) cut ORN calcium from 63 to 19 (70 percent),
  fully rescued by CGP.
- Gain, not offset: CGP raised the slope of the PN input-output function by
  105 percent (nerve stimulation) with no offset change; by odor and glomerulus
  DA1 153 percent, DM2 67 percent, VA3 43 percent, V 0 percent. GABABR2 RNAi in
  ORNs raised the ORN release slope 110 percent; two RNAi copies abolish
  presynaptic inhibition; CGP adds nothing further on PN firing in RNAi flies
  (n = 2), so GABA-B receptors on other cells "do not contribute to this gain
  change" in VA1lm.
- Glomerulus specificity (Fig 5G, graphical, percent decrease in integrated
  dF/F with SKF97541): V about 15, VA3 about 27, VC3/VM4/DM2 55 to 65, DA4
  about 68, VA1d about 80, VA4 about 75, DC2/VA6/VA1lm/DA1/VC1/VM7 85 to 97.
 
- Conflict with paper 1: Root's optical measures find GABA-B only (GABA plus
  picrotoxin still suppresses), whereas Olsen finds a presynaptic GABA-A
  component too; unresolved in both papers.

## 3. Olsen, Bhandawat and Wilson 2010, Neuron 66:287-299

Verified: PMID 20435004, PMC2866644,
[10.1016/j.neuron.2010.04.009](https://doi.org/10.1016/j.neuron.2010.04.009).
In vivo; ORN single-sensillum, antennal LFP, PN whole-cell; responses are
spike rates over a 500 ms odor minus the preceding 500 ms baseline (so all
fits are on baseline-subtracted rates); antagonists picrotoxin 5 uM plus
CGP54626 10 uM applied together.

- Intra-glomerular transform (Eq 1): PN = Rmax * ORN^1.5 / (ORN^1.5 +
  sigma^1.5). Fitted Rmax 170, 167, 163, 144 spikes/s and sigma 16.3, 11.8,
  12.4, 44.8 spikes/s for DM4, DL5, VM7, DM1. Exponent 1.5 (MSE minimum 1.5
  for DL5, 1.6 for VM7). DM1's large sigma reverts to the typical shape under
  antagonists, attributed to odor-evoked intra-glomerular and/or tonic
  inter-glomerular GABA. Simulation defaults: Rmax 165, sigma 12.
- Lateral inhibition is input gain (Eq 2): PN = Rmax * ORN^1.5 / (ORN^1.5 +
  s^1.5 + sigma^1.5), which beats response gain (Eq 3, Rmax scaled by
  1/(1 + s^1.5)) and two subtractive models. s = m * LFP (Eq 4), LFP being the
  integrated antennal field potential over the 500 ms odor (mV.s). m = 10.63
  (VM7) and 4.19 (DL5) spikes/s per mV.s. LFP = (sum over 24 ORN types of
  r_i) / 190 (Eq 5), so s = m * sum(r_i) / 190; with m = 10.63 that is
  s = 0.056 * sum(r_i). Fig 3H (graphical): s reaches about 45 spikes/s at
  5 mV.s for VM7, about 20 for DL5. Two-variable prediction explains 95 percent (VM7) and 87
  percent (DL5) of variance on novel odors.
- GABA-A versus GABA-B share: the 2010 paper never separates them; the
  antagonists were always co-applied, and it cites paper 1 for the split.
  Stronger public odor makes PN responses more transient (Fig 8).

## 4. Resting LN activity in vivo

- Chou et al. 2010, Nat Neurosci 13:439-449, PMID 20139975, PMC2847188,
  [10.1038/nn.2489](https://doi.org/10.1038/nn.2489). Cell-attached before
  break-in, in vivo. Fig 5b (graphical): pan-glomerular LNs spontaneous about
  10.3 +/- 1.6 spikes/s, all other LNs about 5.5 +/- 0.8 spikes/s (mean +/-
  SEM); pan-glomerular cells are 28 percent of recorded LNs and many shut down
  during odor.
- Nagel, Hong and Wilson 2015, Nat Neurosci 18:56-65, PMID 25485755,
  PMC4289142, [10.1038/nn.3895](https://doi.org/10.1038/nn.3895). In vivo,
  45 LNs across three Gal4 subsets: spontaneous 4.6 +/- 2.8 spikes/s (mean +/-
  SD); odor responses transient, often suppressed during long pulses.
- Wilson and Laurent 2005, J Neurosci 25:9069-9079, PMID 16207866,
  PMC6725763,
  [10.1523/JNEUROSCI.2070-05.2005](https://doi.org/10.1523/JNEUROSCI.2070-05.2005).
  GH298 LNs, cell-attached in vivo: 2.3 +/- 0.2 spikes/s (n = 12); whole-cell
  2.2 +/- 0.3.
- Seki et al. 2010, J Neurophysiol 104:1007-1019, PMID 20505124,
  [10.1152/jn.00249.2010](https://doi.org/10.1152/jn.00249.2010): no PMC
  full text; abstract states three classes tonically active, one bursting.
  Rates unresolved here.

Working range: 2 to 10 Hz, with the broadly innervating class at the top.

## 5. Postsynaptic GABA-B on PNs and resting tone

- Wilson and Laurent 2005 (in vivo, GABA iontophoresis 4 to 7 ms pulses into
  the neuropil): picrotoxin 250 uM blocks 46 +/- 5 percent of the PN
  hyperpolarization (n = 14), CGP54626 50 uM blocks 97 +/- 2 percent of the
  remainder (n = 5).
  So the 54 percent slow share is the fraction of a puff-evoked somatic
  hyperpolarization, not a measured conductance. Fig 2 (graphical): whole PN
  response about 6 mV; CGP-sensitive component about 3 mV peak, peaking 0.6 to
  0.8 s after the puff, lasting about 2 s; picrotoxin-sensitive component peaks
  near 150 ms. No conductance in nS is reported. CGP raised spontaneous PN
  spiking "in some cells" (unquantified; compensated by holding current).
  The authors note CGP effects on odor responses "may be mediated partly by
  presynaptic effects on ORN axon terminals".
- Nagel et al. 2015: blocking both receptors "depolarized PNs even in the
  absence of an odor stimulus"; Fig 3b (graphical, mean of 17 PNs, holding
  current set for rest between -50 and -60 mV): pre-odor Vm about -57 mV
  control versus about -52 mV blocked, a 4 to 5 mV resting tone, consistent
  with an increase in spontaneous EPSC size under blockade. Inhibition of
  spontaneous EPSCs after optogenetic LN drive builds slowly, fitted by an
  alpha function with time constant about 25 ms, and functional inhibition
  peaks about 100 ms after LN spiking peaks and outlasts it. The text states
  inhibition "acts primarily on ORN axon terminals, with a smaller effect on PN
  dendrites"; no ratio given.
- Unresolved: any in vivo measurement of the PN GABA-B conductance in nS or as
  a multiple of leak; the effect of CGP54626 alone on PN resting potential or
  spontaneous rate as a number.

## Proposal: a declared presynaptic gain-control form

Replace the slow-GABA postsynaptic conductance on PNs with a divisive factor
on ORN-to-PN transmission, per glomerulus g:

    release_g(t) = ORN_g(t) * f_g(I(t))
    f_g(I) = 1 / (1 + (I / I_half_g)^1.5)           [saturating, divisive]
    tau_I dI/dt = -I + LN_pool(t)                    [tau_I about 25 ms rise]
    plus a slow GABA-B tail with tau_B about 400 to 600 ms, so the effective
    inhibition after a release event decays over 1.5 to 2 s

Equivalently, in rate terms use Olsen 2010 Eq 2 directly: PN = Rmax *
ORN^1.5 / (ORN^1.5 + s^1.5 + sigma^1.5), with s = 0.056 * sum(r_i) over ORN
types (VM7 sensitivity; 0.022 for DL5), Rmax 165, sigma 12, exponent 1.5
(paper 3). The dynamic form above reproduces Eq 2 when I is proportional to
summed ORN drive through the LN pool. Two GABA-B-only facts fix the saturation:
maximal suppression 60 to 70 percent of release in typical glomeruli, up to
about 95 percent in pheromone and palp glomeruli and about 15 percent in V
(paper 2, Fig 5G, graphical), so cap f_g at 1 - S_g with S_g per glomerulus
from that figure. Time course: onset within 250 ms of odor, GABA-A plus
GABA-B in the first 500 ms, GABA-B alone beyond 600 ms, decay over 1.5 to 2 s
(paper 1, Fig 3c and 3f, graphical; paper 5 rise 25 ms, lag 100 ms).

What stays on the PN: a small postsynaptic GABA-B conductance whose resting
effect is 4 to 5 mV (Nagel Fig 3b, graphical), not a 40 to 65 times leak
shunt. If it is kept, scale it so that resting LNs at 5 to 10 Hz produce that
depolarization on blockade and nothing more. Because Olsen 2010 rates are
baseline-subtracted, the resting inhibition is already inside sigma = 12; do
not add a separate tonic s at rest.

Number provenance: exponent 1.5, Rmax, sigma, m, the 190 spikes/s per mV.s
conversion (paper 3, text); 25 ms rise, 100 ms lag, 4 to 5 mV resting tone
(paper 5; the last graphical); percent suppression per glomerulus and 60 to
70 percent typical maximum (paper 2, graphical); time course and dual-receptor
early phase (paper 1, graphical); LN resting range 2 to 10 Hz (papers 4, 5,
Wilson and Laurent, Chou graphical).

Unresolved: the presynaptic versus postsynaptic fraction as a number; the PN
GABA-B conductance in nS; whether presynaptic GABA-A exists (papers 1 and 2
disagree); Seki 2010 rates; how m maps to LN spikes rather than ORN spikes (no
paper measures LN rate against s), so the LN_pool gain must be declared, not
cited.
