# Whole-brain activity targets for the spiking proxy

September 13, 2026. Companion to the
[spikelet-removal finding](../findings/2026-09-13-spikelet-removal.md) and
[landscape section 5](2026-09-13-landscape.md). Every DOI below was resolved
through PubMed ID conversion or metadata lookup in this session; "graphical"
marks values I estimated from a downloaded PMC figure image, with the
uncertainty that implies. Nothing here was simulated.

## 1. Aimon et al. 2019, PLoS Biology 17:e2006732

Verified: PMID 30768592, PMC6395010,
[10.1371/journal.pbio.2006732](https://doi.org/10.1371/journal.pbio.2006732).
Full text read from PMC; Figs 2, 7, 8 downloaded and inspected.

Preparation: head-fixed fly on an air-supported ball, head tilted 45 degrees
or more, cuticle removed, eyes, antennae and legs intact; light-field
microscopy of the near-whole brain; pan-neuronal GCaMP6f at up to 100 Hz
(some sets 200 Hz) or pan-neuronal ArcLight at 200 Hz; probe rise time to
spike peak about 0.15 s (GCaMP6f) and 0.1 s (ArcLight) "in our hands"
(Discussion). States: rest, walking, grooming, plus odor puffs and UV flashes.

- Rest versus walking (Results, Fig 2A, text): "the brain was more active on
  a global scale when the fly walked than when it rested or groomed", global
  average dF/F correlated with walking, R = 0.37 +/- 0.19 (mean +/- SD,
  n = 6 flies). Repeated in a visually impaired mutant, so it is walking, not
  optic flow. Grooming activates only the AMMC, wedge and saddle. The paper
  gives no absolute rest-versus-walk ratio in Hz or percent; Fig 2A is a
  difference map (green wherever walk exceeds rest) covering most of the
  central brain and optic lobes for the pan-neuronal driver and, more
  strongly, for the dopamine driver.
- Fraction of the brain active: not reported per neuron. The proxy is the
  number of activity-related PCA/ICA components: 174 +/- 68 (n = 12 flies)
  for GCaMP6 and 54 +/- 14 (n = 6) for ArcLight; the authors note that
  "some neurons might be silent and thus undetectable" and that several
  neurons contribute to one component (Discussion). With about 10^5
  neurons this is a lower bound of order 10^-3 on independently detectable
  sources, not a fraction of active cells.
- Spontaneous structure at rest (Results, Figs 7 and 8): PN-like components
  in the antennal lobe "were spontaneously active in the absence of odor";
  ArcLight showed oscillations in antennal lobe and lateral horn, fast
  ongoing activity in ellipsoid body and protocerebral bridge, and, in every
  fly examined, "slow, spontaneous switches between the up and down levels of
  activity" in one nodulus and the contralateral protocerebral bridge while
  the fly was not walking. Fig 8 (graphical): dwell times of those up and
  down states are roughly 3 to 15 s over 60 s traces, with 2 to 4 SD steps.
- Time scales after a stimulus (Fig 7, graphical): odor-evoked ArcLight
  transients in AL, MB and LH/SMP rise within a frame or two and return to
  baseline within about 1 to 2 s of a puff; light-onset components in optic
  lobes are similar. These are probe-limited upper bounds on decay time.
- Caveat stated by the authors: ArcLight flies "were usually less active
  after dissection", and the dissection itself may change global state.

## 2. Mann, Gallen, Clandinin 2017, Current Biology 27:2389

Verified: PMID 28756955, PMC5967399,
[10.1016/j.cub.2017.06.076](https://doi.org/10.1016/j.cub.2017.06.076).
Full text read from PMC (Results and STAR Methods).

Preparation: 5-day female, head-fixed and fully immobilized, antennae and
proboscis removed, complete darkness, no stimuli; pan-neuronal GCaMP6m,
two-photon resonant scanning, 2.6 x 2.6 x 7.5 um voxels at 1.91 Hz volume
rate; 18 flies, two 17.4 min sessions (2000 volumes) each; 61 atlas
neuropils. Each voxel "contained the signals from tens of neurons".

- No per-neuron rate or active fraction is reported; the paper measures
  regional time series correlations only.
- 27 percent (501 of 1830) of region pairs are significantly correlated at
  p < 5.46e-7; correlation matrices are stereotyped across flies (R = 0.64
  +/- 0.01 between flies, 0.88 +/- 0.03 within a fly across sessions).
- Correlations live at 0.01 to 0.1 Hz, "approximately one order of magnitude
  lower than our imaging rate" (Results; Fig S3). This is the time scale of
  resting fluctuations they can see: tens of seconds.
- Mean regional correlation to the rest of the brain spans an order of
  magnitude; SMP highest, gorget not significantly connected to anything;
  olfactory regions (AL, LH, MB, SMP, SLP, CRE) are highly interconnected
  even with antennae removed; MB medial lobe correlates with much of the
  brain; FB and EB carry most midline-to-lateral connections; homologous
  bilateral pairs are the strongest inter-hemispheric links.

## 3. Electrophysiological spontaneous rates of identified neurons

Projection neurons. Bhandawat, Olsen, Gouwens, Schlief, Wilson 2007, Nature
Neuroscience 10:1474, verified PMID 17922008, PMC2838615,
[10.1038/nn1976](https://doi.org/10.1038/nn1976). PMC text retrieval
returned an empty body (author manuscript without OA text); Fig 2 image
inspected. Prep: in vivo whole-cell PN recordings, one neuron per brain,
seven identified glomeruli, no behavior. Fig 2b (graphical): pre-odor PN
baseline about 3 to 5 spikes/s, ORN baseline about 5 spikes/s; PN peak about
200 spikes/s at 150 to 200 ms after odor onset, falling to about 50 spikes/s
by 500 ms (half-decay about 100 ms after peak); Fig 2c sustained PN rate
about 60 to 100 spikes/s. The authors state PN responses "rise and
accommodate rapidly" and that time to half-decay is shorter for PNs than
ORNs (Fig 2d, e, text via PMC page). Wilson, Turner, Laurent, Science
303:366 (PMID 14684826,
[10.1126/science.1090782](https://doi.org/10.1126/science.1090782),
published online December 18, 2003) is identity-verified only; no full text
was retrievable here, so no number is taken from it.

Kenyon cells. Turner, Bazhenov, Laurent 2008, J Neurophysiol 99:734, verified
PMID 18094099, [10.1152/jn.01283.2007](https://doi.org/10.1152/jn.01283.2007).
Closed access (Unpaywall and Semantic Scholar report no OA copy; publisher
returned 403); its KC spontaneous rate and per-odor spike counts are
UNRESOLVED from this source. The abstract confirms in vivo whole-cell KC
recordings, sparse selective responses, about 10 PNs per KC, high thresholds.
Substitutes that were read:
- Gruntman and Turner 2013, Nat Neurosci 16:1821, PMC3908930,
  [10.1038/nn.3547](https://doi.org/10.1038/nn.3547): whole-cell KCs with
  antennae removed to reduce baseline synaptic activity; baseline spiking was
  subtracted "although most cells had a baseline rate of zero" (Methods); a
  significant light-evoked response was defined as more than 0.5 spikes per
  trial and occurred only in KCs with three or five connected claws.
- Murthy, Fiete, Laurent 2008, Neuron 59:1009, PMC2654402,
  [10.1016/j.neuron.2008.07.040](https://doi.org/10.1016/j.neuron.2008.07.040):
  50 KCs in vivo whole-cell; "KCs respond with few spikes to only a few (if
  any) of the odors"; response probability 18.6 percent of odors for the
  labeled subset versus 49 percent for unlabeled KCs by their criterion, and
  6.7 percent by the stricter locust criterion. No spontaneous rate given.
- Honegger, Campbell, Turner 2011, J Neurosci 31:11772, PMC3180869,
  [10.1523/JNEUROSCI.1099-11.2011](https://doi.org/10.1523/JNEUROSCI.1099-11.2011):
  identity verified (GCaMP3, more than 100 KCs, about 5 percent of the
  population, sparse and concentration-invariant); PMC full text body was
  empty in this session, so its per-odor responding fraction is not quoted.

MBONs. Hige, Aso, Rubin, Turner 2015, Nature 526:258, PMC4860018,
[10.1038/nature15396](https://doi.org/10.1038/nature15396) (the DOI
10.1038/nn.4051 in the task brief resolves to an unrelated microglia
commentary and was rejected): MBON-alpha2sc whole-cell showed "spiking
responses to every odor in every whole-cell recording"; rates were measured
0.5 to 3.5 s after valve opening with baseline subtracted, but no baseline
number is printed. Hige, Aso, Modi, Rubin, Turner 2015, Neuron 88:985,
PMC4674068,
[10.1016/j.neuron.2015.11.003](https://doi.org/10.1016/j.neuron.2015.11.003):
MBON-gamma1pedc in vivo whole-cell, 1 s odor, spikes counted 0 to 1.4 s,
118 +/- 8 spikes per OCT response before pairing (n = 7; text). Fig 1E
(graphical, low resolution): pre-odor baseline about 5 to 10 spikes/s, peak
about 140 spikes/s, return to baseline within about 0.3 s of odor offset.

Central complex. Turner-Evans et al. 2017, eLife 6:e23496, PMC5440168,
[10.7554/eLife.23496](https://doi.org/10.7554/eLife.23496): P-EN loose-patch
in tethered walking flies, 3.9 +/- 2.6 Hz during standing epochs (Methods);
rate modulation by turning 5.6 +/- 3.7 Hz (n = 12; text).

Descending neurons: no spontaneous rate found in the PubMed searches run
(two queries, zero hits); unresolved.

## 4. Population activity fractions from imaging

Pacheco, Thiberge, Pnevmatikakis, Murthy 2021, Nature Neuroscience 24:93,
PMC7783861,
[10.1038/s41593-020-00743-y](https://doi.org/10.1038/s41593-020-00743-y).
Text and Fig 2 read. Prep: head-fixed, GCaMP6s pan-neuronal, volumetric
two-photon, 33 flies, no behavior tracking in the main set. 19,036 auditory
ROIs (functional units, not neurons); 33 of 36 central-brain neuropils
contain auditory responses. Fig 2e, fraction of voxels with auditory activity
(graphical): AMMC about 100 percent, WED about 80, MB calyx about 75, LH
about 70, MB vertical lobe about 60, SAD and BU about 50, most other
neuropils 10 to 30, SMP about 10. Trial variance is not explained by
spontaneous movement. This gives a stimulus-evoked spatial spread, not a
resting active fraction or a rate. Brezovec et al. 2024, Curr Biol 34:710
(PMID 38242122,
[10.1016/j.cub.2023.12.063](https://doi.org/10.1016/j.cub.2023.12.063)) is
identity-verified but has no PMC text; not read. No Drosophila voltage-imaging
paper reporting a whole-brain mean rate per neuron was found; that quantity
appears to be unmeasured.

## 5. Usable targets for the spiking model

| Target | Value | State, window | Source, location |
| --- | --- | --- | --- |
| PN spontaneous rate | 3 to 5 Hz (graphical) | quiescent, pre-odor 100 ms | Bhandawat 2007 Fig 2b |
| PN evoked peak / sustained | ~200 Hz / 60 to 100 Hz (graphical) | odor, 0.5 s | Bhandawat 2007 Fig 2b,c |
| PN decay after peak | half-decay ~100 ms (graphical) | odor still on | Bhandawat 2007 Fig 2b |
| KC spontaneous rate | ~0 Hz ("most cells ... zero") | antennae removed | Gruntman 2013 Methods |
| KC odor response probability | 7 to 19 percent of odors (strict to lenient) | 1 s odor | Murthy 2008 text |
| MBON-gamma1pedc baseline | 5 to 10 Hz (graphical) | pre-odor | Hige 2015 Neuron Fig 1E |
| PPL1-gamma1pedc baseline | 20.1 +/- 1.0 spikes/s (n = 20, Source Data) | in vivo voltage imaging, rest | Huang 2024 Nature doi:10.1038/s41586-024-07819-w; docs/research/2026-09-14-dan-resting-rate.md |
| MBON-gamma1pedc evoked | 118 spikes in 1.4 s; back to baseline in ~0.3 s | 1 s odor | Hige 2015 Neuron text, Fig 1E |
| P-EN standing rate | 3.9 +/- 2.6 Hz | tethered, standing | Turner-Evans 2017 Methods |
| Global rest vs walk | walking raises brain-wide dF/F, R = 0.37 +/- 0.19 | behaving, n = 6 | Aimon 2019 Results |
| Resting slow structure | region correlations at 0.01 to 0.1 Hz; 27 percent of pairs | immobilized, 17 min | Mann 2017 Results |
| Resting state switching | up/down dwell 3 to 15 s (graphical), CX only | not walking | Aimon 2019 Fig 8 |
| Evoked decay, whole brain | back to baseline within 1 to 2 s (probe-limited) | odor puff | Aimon 2019 Fig 7 |
| Fraction of neurons active per second at rest | UNRESOLVED; no paper measures it | | |

Ranked violations by the proxy (rest: 0 Hz everywhere; sustained state:
2 to 3 percent of cells at 20 to 30 Hz indefinitely):

1. Sustained state never decays. Every measured evoked response returns to
   baseline within 0.3 s (MBON), about 1 s (PN, mostly by 500 ms) or 1 to
   2 s probe-limited (whole brain). An indefinite 10,000 spikes per 100 ms
   plateau violates all three.
2. Sustained per-cell rate of 20 to 30 Hz in thousands of central cells.
   Measured non-sensory baselines are 0 (KC), 4 (P-EN), 3 to 5 (PN), 5 to
   10 Hz (MBON); 20 to 30 Hz is an evoked-response level, not a background.
3. Rest is exactly silent. Resting recordings show low but nonzero
   background (PN, MBON, P-EN a few Hz), slow 0.01 to 0.1 Hz coordinated
   fluctuations and spontaneous PN-like activity in the antennal lobe; total
   silence is the wrong fixed point, though it is the smaller error.
4. Rest-to-walk contrast is absent: the proxy has no walking-driven global
   increase and no localized grooming increase to compare against Aimon's
   maps. Least important now, since it needs a body signal.

Which fraction of neurons the biology activates per second at rest is the one
quantity the model most needs and no source provides; the closest proxies are
the low single-cell baselines above and Aimon's remark that some neurons are
silent.
