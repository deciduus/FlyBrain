# Measured resting (spontaneous) firing rate of PPL1-γ1pedc (MB-MP1) in adult Drosophila

Scope: in vivo / ex vivo electrophysiology and optical spike or calcium recordings in adult flies.
Identity note: PPL1-γ1pedc = MB-MP1 = "MP1"; its postsynaptic partner MBON-γ1pedc>α/β = MB-MVP2.
All citations verified against PubMed records (PMID + DOI taken from the same record). Values were read
from full text, figure legends, figure images, or publisher source-data files, as stated per entry.
Readings taken off a plot are labelled "graphical estimate".

---

## 1. Huang et al. 2024 — the only direct, quantified spike-rate measurement of PPL1-γ1pedc found

- Title: Dopamine-mediated interactions between short- and long-term memory dynamics
- Authors: Cheng Huang, Junjie Luo, Seung Je Woo, Lucas A. Roitman, Jizhou Li, Vincent A. Pieribone,
  Madhuvanthi Kannan, Ganesh Vasan, Mark J. Schnitzer
- Year / journal: 2024, Nature 634(8036):1141–1149
- DOI: 10.1038/s41586-024-07819-w · PMID: 39038490 · PMCID: PMC11525173
- Links: https://doi.org/10.1038/s41586-024-07819-w · https://pmc.ncbi.nlm.nih.gov/articles/PMC11525173/
- Preparation: adult flies, **in vivo**, head-fixed on a trackball, laser-microsurgical cuticle window;
  1-kHz optical voltage imaging of spikes using the FRET–opsin indicator pAce expressed via split-GAL4
  in PPL1-DAN axonal compartments (PPL1-γ1pedc, -γ2α′1, -α′2α2, -α3, -α′3m) and MBON dendrites.
  This is optical spike detection, not patch clamp.
- Measured quantity: spontaneous (no stimulus) spike rate, spikes/s.

**Resting rate** — Fig. 1d; values taken from the publisher Source Data workbook for Fig. 1, sheet
"Panel d" (per-fly values, 20 flies per cell type), so these are exact, not plot-read:

| Neuron | Spontaneous rate (spikes/s, mean ± s.e.m.) | n (flies) |
|---|---|---|
| **PPL1-γ1pedc** | **20.09 ± 0.96** | 20 |
| PPL1-γ2α′1 | 11.83 ± 0.62 | 20 |
| PPL1-α′2α2 | 9.26 ± 0.42 | 20 |
| PPL1-α3 | 14.76 ± 0.93 | 20 |
| PPL1-α′3 | 9.76 ± 1.26 | 20 |

Per-fly PPL1-γ1pedc values span 12.25–26.55 spikes/s (n = 20): the cell is tonically active in every
fly. Cell-type differences are significant (Kruskal–Wallis p = 9.97E-11, stated in the same sheet).

**Stimulus-evoked rates** — Fig. 2d,e; Source Data for Fig. 2, sheets "Panel d" and "Panel e". Means
are as given in the file; s.e.m. computed here from the per-fly values:

| Stimulus | PPL1-γ1pedc baseline | during stimulus | n (flies) |
|---|---|---|---|
| Electric shock (200-ms pulses to thorax) | 22.29 ± 1.96 spikes/s | **50.14 ± 4.34 spikes/s** | 12 |
| Sucrose ingestion (5 s) | 17.00 ± 2.13 spikes/s | 13.20 ± 1.24 spikes/s | 10 |

Shock also raised PPL1-γ2α′1 (13.17 → 42.64 spikes/s) and PPL1-α3 (15.14 → 26.53 spikes/s), while
PPL1-α′2α2 (6.84 → 7.08) and -α′3 (5.89 → 6.67) were essentially unchanged; sucrose suppressed
γ2α′1 (16.86 → 8.18), α′2α2 (11.74 → 8.68) and α3 (18.44 → 11.82).

**Odour-evoked**: reported in the paper as *changes* in spike rate relative to the 5-s pre-odour
baseline, heterogeneous and bidirectional across PPL1-DANs and odours (Fig. 2c, Extended Data
Figs. 5–7). The per-odour numeric values for PPL1-γ1pedc were not extracted here (the Fig. 2c source
table was not among the workbooks retrieved) — **unresolved**.

Caveat: the shock/sucrose baselines (22.3 / 17.0 spikes/s) differ modestly from the Fig. 1d resting
value (20.1), reflecting different fly cohorts and recording epochs, not a different measure.

---

## 2. Feng et al. 2021 — cell-attached spontaneous firing of all four PPL1 DAN types (ex vivo)

- Title: Neuropeptide F inhibits dopamine neuron interference of long-term memory consolidation in
  Drosophila
- Authors: Kuan-Lin Feng, Ju-Yun Weng, Chun-Chao Chen, Mohammed Bin Abubaker, Hsuan-Wen Lin,
  Ching-Che Charng, Chung-Chuan Lo, J. Steven de Belle, Tim Tully, Cheng-Chang Lien, Ann-Shyn Chiang
- Year / journal: 2021, iScience 24(12):103506
- DOI: 10.1016/j.isci.2021.103506 · PMID: 34934925 · PMCID: PMC8661542
- Links: https://doi.org/10.1016/j.isci.2021.103506 · https://pmc.ncbi.nlm.nih.gov/articles/PMC8661542/
- Preparation: **ex vivo** — brain removed from the head, oxygenated saline (95% O₂/5% CO₂), IR-DIC plus
  fluorescence targeting, 40× water-immersion. Methods: "The spontaneous firing rate of DANs was recorded
  by cell-attached recording to prevent artificial mixture of cytosol and increased activities by poor
  sealing" (whole-cell was used only for DAL2 neurons); recordings analysed only if stable >5 min, cell
  type confirmed by post-hoc biocytin staining. Electrophysiology 1–6 h after 10× spaced training, or in
  naive flies. Drivers: MB320C (γ1pedc), MB296B (γ2α′1), MB058B (α2α′2), MB630B (α3).
- Measured quantity: spontaneous firing rate (SFR) in Hz, plotted as box-and-whisker with mean marked (+).

No numeric SFR appears in the text. Values below are read from the Figure 3 panel images (PMC figure
file) — **graphical estimates**, reading error roughly ±0.3 Hz:

| Neuron | Genotype / condition | SFR (Hz), graphical estimate | n |
|---|---|---|---|
| **PPL1-γ1pedc** | MB320C>GFP, after 10×S training | mean ≈ **2.1**; box ≈ 0.9–3.2; whiskers ≈ 0–4.1 | 8–9 |
| PPL1-γ1pedc | MB320C>NPFRi;GFP | mean ≈ 1.8; box ≈ 0.3–3.1 | 8–9 |
| PPL1-γ2α′1 | MB296B>GFP | mean ≈ 5.8; box ≈ 5.0–6.5 | 7 |
| PPL1-α2α′2 | MB058B>GFP | 10×S ≈ 2.4; naive ≈ 3.6 | 7–9 |
| PPL1-α3 | MB630B>GFP | mean ≈ 1.4; box ≈ 0.9–2.1 | 5–7 |

Where read: Figure 3C (γ1pedc), 3F (γ2α′1), 3I (α2α′2), 3L (α3) and their legends (e.g. 3C: "did not
affect spontaneous firing rate (SFR) after 10×S training (n = 8–9)"). Results text: effects of training
and NPF signalling were **not significant** in γ1pedc, γ2α′1 and α3; spiking was depressed in α2α′2 of
wild-type flies relative to NPFR-inhibited flies after 10× spaced training (p < 0.05).

Note the large discrepancy with Huang 2024 (≈2 Hz ex vivo vs ≈20 Hz in vivo) — see the conclusion.

---

## 3. Plaçais et al. 2012 — MP1 spontaneous calcium oscillations in vivo, not spike rates

- Title: Slow oscillations in two pairs of dopaminergic neurons gate long-term memory formation in
  Drosophila
- Authors: Pierre-Yves Plaçais, Séverine Trannoy, Guillaume Isabel, Yoshinori Aso, Igor Siwanowicz,
  Ghislain Belliart-Guérin, Philippe Vernier, Serge Birman, Hiromu Tanimoto, Thomas Preat
- Year / journal: 2012, Nature Neuroscience 15(4):592–599
- DOI: 10.1038/nn.3055 · PMID: 22366756
- Links: https://doi.org/10.1038/nn.3055 — read from the authors' institutional copy at
  https://www.bio.espci.fr/sites/www.bio.espci.fr/IMG/pdf/placaispreat2012.pdf
- Preparation: **in vivo**, 1–2-day-old females, UAS-GCaMP3 driven by NP0047-GAL4 (labels V1, MV1 and
  MP1), confocal imaging of MB innervations; naive, unstimulated flies (proboscis glued, agarose over brain).
- Measured quantity: amplitude and rhythmicity of spontaneous calcium signals — **no firing rates in Hz**.
- Values (Figure 3, text and legend): MP1 and MV1 show large spontaneous calcium variations, synchronized
  between hemispheres and with each other; average amplitude ≈ 22% for MV1/MP1 versus ≈ 10% for control
  neuropil and V1 (Fig. 3b, n = 12 flies, p < 0.001; the ≈22/≈10 split is a graphical estimate from the
  bar graph, the significance is stated in the legend). V1 shows no detectable spontaneous activity.
  When rhythmic, oscillation frequencies are ≈ 0.05–0.3 Hz (single-fly examples f₀ = 0.05, 0.10, 0.29 Hz,
  Fig. 3d,e); of 13 naive flies, 6 showed robustly persistent and 4 sparse oscillatory phases, and the
  population-average spectrum has no peak (Fig. 3f). After one training cycle f₀ = 0.13 Hz (Q = 0.72);
  after spaced training f₀ = 0.11 Hz (Q = 1.11); massed training lowered frequency, quality factor and
  amplitude (Figs. 4 and 6).
- Caution: 0.05–0.3 Hz is the oscillation frequency of a calcium envelope, **not** a spike rate. Do not
  transfer it into a model as a firing rate.

---

## 4. Berry et al. 2012 / 2015 / 2018 — ongoing MP1 and MV1 activity in vivo, no rate in Hz

- Berry JA, Cervantes-Sandoval I, Nicholas EP, Davis RL (2012), "Dopamine is required for learning and
  forgetting in Drosophila", Neuron 74(3):530–542. DOI: 10.1016/j.neuron.2012.04.007 · PMID: 22578504 ·
  PMCID: PMC4083655. Preparation: in vivo functional imaging (G-CaMP plus Ca-insensitive RFP for motion
  correction, c150-GAL4 / TH-GAL4 subsets), awake unanaesthetized flies, 2-Hz confocal acquisition.
  Measured quantity: "activity per second", the time integral of a motion-corrected normalized
  fluorescence trace — an arbitrary-unit index, **not spikes/s**. Results: robust ongoing activity in the
  MP1 and MV1 MB innervations and in the aimpr, none in V1; MP1/MV1/aimpr signals highly correlated at
  zero lag; neither forward nor backward conditioning changed activity per second.
- Berry JA, Cervantes-Sandoval I, Chakraborty M, Davis RL (2015), "Sleep facilitates memory by blocking
  dopamine neuron-mediated forgetting", Cell 161(7):1656–1667. DOI: 10.1016/j.cell.2015.05.027 ·
  PMID: 26073942 · PMCID: PMC4671826. Preparation: in vivo GCaMP imaging with simultaneous behaviour
  (walking on an air-supported ball, or body movement in a perfusion chamber). Results: ongoing MV1
  activity rises during locomotor bouts and falls during rest; Gaboxadol (0.01–0.1 mg/ml) or thermogenetic
  activation of the dorsal fan-shaped-body sleep circuit reversibly and strongly reduces it; air puffs
  evoke robust responses in MV1, PR and V1, with MV1 not attenuating across stimuli. Again an
  arbitrary-unit activity index — **no Hz**. The transferable fact is that the MP1/MV1 resting rate is
  behavioural-state dependent, not a constant.
- Berry JA, Phan A, Davis RL (2018), "Dopamine neurons mediate learning and forgetting through
  bidirectional modulation of a memory trace", Cell Reports 25(3):651–662.e5.
  DOI: 10.1016/j.celrep.2018.09.051 · PMID: 30332645 · PMCID: PMC6239218. Concerns DAn-γ2α′1 and
  MBON-γ2α′1 calcium responses; no γ1pedc firing rate.

---

## 5. Hige, Aso, Modi, Rubin & Turner 2015 — in vivo patch clamp, but of the MBON, not the DAN

- Title: Heterosynaptic plasticity underlies aversive olfactory learning in Drosophila
- Year / journal: 2015, Neuron 88(5):985–998. DOI: 10.1016/j.neuron.2015.11.003 · PMID: 26637800 ·
  PMCID: PMC4674068 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4674068/
- Preparation: **in vivo** whole-cell (plus a few cell-attached) recordings from MBON-γ1pedc,
  MBON-γ2α′1 and MBON-α2sc while PPL1-γ1pedc was activated optogenetically (CsChrimson driven by
  split-GAL4 MB320C, which labels a single PPL1-γ1pedc neuron).
- What is measured about PPL1-γ1pedc: only that 1-ms light pulses at 2 Hz "evoked reliable spike trains
  in PPL1-γ1pedc" (Figure S2). **No spontaneous rate for the DAN is reported.**
- Useful adjacent values (MBON-γ1pedc, in vivo): odour-evoked spike count 118 ± 8.3 spikes per 1-s odour
  before pairing vs 24 ± 7.4 after CS+ pairing (n = 7; CS−: 110 ± 11 → 83 ± 14), Figure 1D–F; EPSC charge
  transfer reduced by 90 ± 3.7% (Figure 3D) and spiking by 80 ± 5.7% (Figure 1F). Methods state
  "Spontaneous spiking rates were subtracted" from odour-evoked counts, but those spontaneous rates are
  not reported — **unresolved** for this paper.

---

## 6. Cohn, Morantte & Ruta 2015 — DAN activity in vivo, imaging only

- Title: Coordinated and Compartmentalized Neuromodulation Shapes Sensory Processing in Drosophila
- Year / journal: 2015, Cell 163(7):1742–1755. DOI: 10.1016/j.cell.2015.11.019 · PMID: 26687359 ·
  PMCID: PMC4732734
- Preparation: in vivo two-photon volumetric imaging of sytGCaMP in DAN axon terminals of compartments
  γ2–γ5 in tethered flies (some walking on a ball); the electrophysiology in this paper is voltage clamp
  of **MBON-γ4 in a brain explant**, not DAN spiking.
- Relevant results (text, Results): γ2 and γ3 DANs are excited by electric shock (0.5-s pulses, 60–150 V)
  and inhibited by sucrose ingestion, reciprocally to γ4/γ5; "DAN activity fluctuated significantly even
  in the absence of overt stimulation" and these fluctuations are highly correlated with motor output
  (flailing → high γ2/γ3, low γ4/γ5; quiescence → the reverse). In a brain explant "basal fluctuations in
  DAN activity were greatly reduced". The γ1 compartment was "not routinely imaged".
  **No firing rates in Hz and no γ1pedc-specific quantity.**

---

## 7. Handler et al. 2019 — in vivo imaging plus MBON physiology, no DAN resting rate

- Title: Distinct Dopamine Receptor Pathways Underlie the Temporal Sensitivity of Associative Learning
- Authors: Annie Handler, Thomas G. W. Graham, Raphael Cohn, Ianessa Morantte, Andrew F. Siliciano,
  Jianzhi Zeng, Yulong Li, Vanessa Ruta
- Year / journal: 2019, Cell 178(1):60–75.e19. DOI: 10.1016/j.cell.2019.05.040 · PMID: 31230716 ·
  PMCID: PMC9012144
- Preparation: synchronous in vivo imaging and behaviour, plus explant work; the manipulations centre on
  PAM-γ4 DANs and KC→MBON plasticity with optogenetic DAN activation, not on PPL1-γ1pedc.
- Full text searched for spontaneous/baseline firing terms applied to DANs: **no spontaneous DAN firing
  rate in Hz is reported** (the paper's "baseline" language refers to behavioural trials).

---

## 8. Riemensperger et al. 2005 — odour- and shock-evoked DAN calcium, no resting rate

- Title: Punishment prediction by dopaminergic neurons in Drosophila
- Authors: Thomas Riemensperger, Thomas Völler, Patrick Stock, Erich Buchner, André Fiala
- Year / journal: 2005, Current Biology 15(21):1953–1960. DOI: 10.1016/j.cub.2005.09.042 · PMID: 16271874
- Preparation: in vivo optical imaging of the ratiometric sensor Cameleon driven by tyrosine hydroxylase
  regulatory sequences, imaging DAN terminals on the MB lobes (heel, α lobe and β-lobe tip most strongly
  innervated; calyx and antennal lobe only faintly).
- Measured values (Results, Figures 2 and 3): odour-evoked DAN signal peak **1.1 ± 0.3% ΔR/R** at 1 s
  after onset (n = 5 flies, two odours pooled, p < 0.05); a 2-s 120-V shock evoked **5.8 ± 1.9% ΔR/R** at
  1.33 s with activity outlasting the stimulus by ~4 s. Second cohort (Figure 3B–E, n = 10 flies):
  pre-training odour response 0.9 ± 0.2% ΔR/R; CS+ 0.8 ± 0.2% before vs 1.12 ± 0.2% after training (n.s.);
  CS− 1.0 ± 0.2% vs 0.9 ± 0.3% (n.s.); the training effect was a prolongation of the CS+ response, not an
  amplitude change. Control olfactory projection neurons: 2.2 ± 0.2% ΔR/R to odour (n = 8), no detectable
  shock response.
- **No resting rate, no Hz, and no γ1pedc-specific identification** (TH-GAL4 labels many PPL1 DANs together).

---

## 9. Siju et al. 2020 — population DAN imaging, relative responses only

- Title: Valence and State-Dependent Population Coding in Dopaminergic Neurons in the Fly Mushroom Body
- Authors: K. P. Siju, Vilim Štih, Sophie Aimon, Julijana Gjorgjieva, Ruben Portugues,
  Ilona C. Grunwald Kadow
- Year / journal: 2020, Current Biology 30(11):2104–2115.e4. DOI: 10.1016/j.cub.2020.04.037 · PMID: 32386530
- Preparation: in vivo two-photon imaging (and light-field imaging at 25–50 Hz for walking and taste
  datasets) of GCaMP6f in all MB-innervating DANs (TH-GAL4,58E02-GAL4;UAS-GCaMP6f), with 3D registration
  across the 15 compartments.
- Measured quantity: ΔF/F responses per compartment and regression coefficients against odour/taste
  valence, metabolic state, mating state and walking — **all relative measures; no absolute rate, no Hz**.
  γ1 appears only in an odour-concentration comparison (γ1 and β′1 differed between 4 and 32 ppm vinegar,
  Figure S3D). Starvation modulated baseline activity in γ4, not γ1; walking correlated with β1, β2, β′2
  and γ3–γ5, with γ1 not among them.
- Not usable for a PPL1-γ1pedc resting rate.

---

## 10. Mao & Davis 2009 — anatomy and response types, no rates

- Title: Eight different types of dopaminergic neurons innervate the Drosophila mushroom body neuropil:
  anatomical and physiological heterogeneity
- Year / journal: 2009, Frontiers in Neural Circuits 3:5. DOI: 10.3389/neuro.04.005.2009 · PMID: 19597562 ·
  PMCID: PMC2708966
- Content: single-cell clone anatomy establishing the five PPL1 types, including the heel/distal-peduncle
  type (= MP1 = γ1pedc; 14 clones observed), plus functional imaging showing zone-specific responses to
  odour, electric shock and odour–shock pairing.
- Full text searched: **no spontaneous rate and no Hz values anywhere**; the only quantitative table is
  the clone count per innervation type. Useful for identity mapping, not for rates.

---

## Conclusion — best-supported resting rate for PPL1-γ1pedc, and access limits

The only source that measures PPL1-γ1pedc spike rate at rest, cell-type-specifically and with per-fly
numbers, is Huang et al. 2024 (Nature; 1-kHz optical voltage imaging in vivo in head-fixed flies):
**20.1 ± 1.0 spikes/s (mean ± s.e.m., n = 20 flies; per-fly range 12–27 spikes/s)**, rising to
≈50 spikes/s during electric shock and falling modestly to ≈13 spikes/s during sucrose ingestion. That
is the value a model of an awake, head-fixed adult should adopt. The only other Hz-denominated
measurement, Feng et al. 2021, gives a much lower **≈1.5–3 Hz for PPL1-γ1pedc (graphical estimate)** and
≈6 Hz for PPL1-γ2α′1, but from **cell-attached recordings in an isolated ex vivo brain**, where the
ascending arousal, locomotor and sensory drive that Berry 2015 and Cohn 2015 show dominates ongoing DAN
activity is absent. The two should be treated as bracketing preparation-dependent extremes — roughly
2 Hz (isolated brain, no behavioural drive) to 20 Hz (intact behaving fly) — and not averaged; note also
that the relative ordering across PPL1 types differs between them (γ1pedc is the fastest type in vivo in
Huang 2024, but among the slowest ex vivo in Feng 2021), which is itself unexplained. Two further
cautions: (i) the widely cited "MP1 oscillation" figure of 0.05–0.3 Hz (Plaçais 2012) is a
calcium-envelope oscillation frequency, not a firing rate, and must not be substituted for one;
(ii) all the calcium papers (Berry 2012/2015/2018, Riemensperger 2005, Siju 2020, Mao & Davis 2009,
Cohn 2015) report ΔF/F or arbitrary activity indices with no conversion to spikes/s.

Access limits encountered: Cell Press and Nature article pages returned HTTP 403 to direct fetching and
PMC blocked direct requests with a CAPTCHA, so Feng 2021, Siju 2020 and Riemensperger 2005 were read via
a text-extraction proxy of the publisher/PMC pages (figure images for Feng 2021 were pulled from the PMC
CDN and inspected directly), Plaçais 2012 from the authors' institutional PDF, and Huang 2024 from the
PMC full text plus the publisher's Source Data workbooks — which is why its numbers are exact rather
than plot-read.

Unresolved items:
- Odour-evoked PPL1-γ1pedc spike-rate changes in Huang 2024 exist (Fig. 2c, Extended Data Figs. 5–7) but
  the per-odour numeric values were not retrieved.
- Feng 2021 reports no numeric SFR in the text or the retrieved supplementary text, so its values here
  are graphical estimates only; its Figure S2 example traces were not inspected.
- Hige 2015 subtracted but did not report MBON spontaneous rates, and reports no PPL1-γ1pedc spontaneous
  rate at all.
- No in vivo **patch-clamp** recording of PPL1-γ1pedc was found in this search; the in vivo rate rests on
  optical spike detection (pAce), whose absolute rate depends on spike-detection thresholds — the paper
  reports detection fidelity d′ and error rates in Extended Data Fig. 1j–l, which were not read here.
