# How DAN activity level maps to KC→MBON plasticity: measured constraints

Purpose: the simulator applies the Handler et al. 2019 timing kernel per (KC spike, DAN spike) pair.
Because PPL1-γ1pedc fires tonically at ~20 spikes/s in vivo (Huang 2024), a per-spike kernel with a
net-positive integral potentiates every active KC synapse all the time. This note collects the
published measurements that constrain how DAN activity *level* (rate, duration, pulse count, dopamine
concentration) maps to depression versus potentiation, so the mapping can be taken from data rather
than chosen.

Conventions: PPL1-γ1pedc = MB-MP1 = "MP1"; PPL1-γ2α′1 = MV1; MBON-γ1pedc>α/β = MB-MVP2. Every
citation below was resolved through PubMed (PMID and DOI from the same record); what was actually read
is stated per entry (full text via PMC, publisher PDF, figure image, or abstract only). Numbers read
off a plot are labelled "graphical estimate".

---

## Question 1 — Does tonic/baseline PPL1-γ1pedc activity produce plasticity or memory by itself?

Short answer: yes, but in the *erasing* direction. Ongoing DAN activity after learning drives
forgetting, i.e. it moves depressed KC→MBON synapses back toward baseline (and, in an explant with
prolonged DAN drive, above baseline). No paper shows that ongoing DAN activity writes an association
or depresses synapses in the absence of coincident KC activity.

### 1a. Berry, Cervantes-Sandoval, Nicholas & Davis 2012 — Neuron
- Title: Dopamine is required for learning and forgetting in Drosophila
- Neuron 74(3):530–542. DOI: 10.1016/j.neuron.2012.04.007 · PMID 22578504 · PMCID PMC4083655
- https://doi.org/10.1016/j.neuron.2012.04.007 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4083655/
- Read: full text (PMC). Figure numbers are stripped from the PMC text; locations below are from the
  Results order and the abstract.
- Measurements (aversive T-maze, 12 × 90 V shocks paired with 1 min odour):
  - Blocking DAN output (TH-GAL4 or c150-GAL4 > shibire^ts, 32 °C) for ≥40 min after training
    **enhanced 3-h memory**; maximal with 80 min of blockade at any time between training and test
    (Results, first section; Fig. 1). The preserved memory was labile (abolished by cold shock at 2 h)
    and was gone by 16–24 h (Results, "Blocking c150-gal4 DAN Output ... Preserves Labile Memory").
  - Stimulating DANs (TrpA1, 32 °C) for ≥5 min after training decreased 3-h memory; **≥20 min of
    stimulation abolished it**; 20 min just before a 6-h test also erased consolidated (cold-resistant)
    aversive memory and 20–80 min erased appetitive memory (Results, "Stimulation of ... DANs Induces
    Forgetting").
  - In vivo GCaMP imaging: MP1 and MV1 innervations show "robust, ongoing Ca-based activity" in naive,
    forward- and backward-conditioned awake flies; V1 is silent; MP1/MV1/aimpr activity is synchronized
    (zero-lag cross-correlation); learning did not change "activity per second" (Results, "MP1 and MV1
    DANs Display Synchronized Ongoing Activity"). Units are an arbitrary activity index, not spikes/s.
  - DAMB (Dop1R2) null mutants: memory retained up to 24 h when Canton-S had forgotten completely;
    slight immediate-memory deficit; impaired reversal learning (Results, "The Dopamine Receptor DAMB
    Is Specifically Required for Forgetting").
- Direction: ongoing activity → memory loss (toward the naive state). Mechanism proposed: dDA1 for
  acquisition, DAMB for forgetting. Discussion states explicitly that dopamine in isolation elevates
  cAMP "independently of rutabaga", so the tonic signal is not the coincidence signal.

### 1b. Berry, Cervantes-Sandoval, Chakraborty & Davis 2015 — Cell
- Title: Sleep Facilitates Memory by Blocking Dopamine Neuron-Mediated Forgetting
- Cell 161(7):1656–1667. DOI: 10.1016/j.cell.2015.05.027 · PMID 26073942 · PMCID PMC4671826
- https://doi.org/10.1016/j.cell.2015.05.027 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4671826/
- Read: full text (PMC).
- Measurements: MV1 ongoing GCaMP activity rises on transition into locomotor bouts and falls at rest
  (Fig. 1; correlation strongest below 0.002 Hz). Gaboxadol 0.01–0.1 mg/ml perfusion or thermogenetic
  activation of the dorsal fan-shaped-body sleep circuit reversibly suppressed MV1 and PR activity
  (Figs. 2–3) and enhanced 3–8 h memory; 2-s mechanical stimuli every minute for 80 min after training
  reduced 3-h memory, and blocking c150 DANs during that stimulation abolished the effect (Fig. 5).
  Air puffs evoke robust MV1/PR/V1 responses; MV1 did not attenuate across stimuli (Fig. 5).
- Direction: the tonic forgetting signal is behaviour-state dependent, not constant; higher ongoing
  DAN activity → faster forgetting. No absolute rate (no Hz).

### 1c. Berry, Phan & Davis 2018 — Cell Reports (direction of the change, at the synapse)
- Title: Dopamine Neurons Mediate Learning and Forgetting through Bidirectional Modulation of a
  Memory Trace
- Cell Rep 25(3):651–662.e5. DOI: 10.1016/j.celrep.2018.09.051 · PMID 30332645 · PMCID PMC6239218
- https://doi.org/10.1016/j.celrep.2018.09.051 · https://pmc.ncbi.nlm.nih.gov/articles/PMC6239218/
- Read: full text (PMC) plus the PMC page for STAR Methods.
- Compartment: γ2α′1 (DAn-γ2α′1 = MV1, MBOn-γ2α′1), in vivo GCaMP; not γ1pedc, but the same class of
  PPL1 "forgetting" DAN.
- Measurements: pairing odour with 12 × 90 V shocks fully depressed the CS+ response of MBOn-γ2α′1
  with no change to CS− (Fig. 2). A post-learning 150 V, 12× unpaired shock **restored** the CS+ response
  after weak (45 V) training but not after 90 V training (Fig. 3). Three single-shock pairings depressed
  CS+, and three subsequent unpaired shocks restored it (Fig. 4). Optogenetically, 6 × 1-ms LED pulses at
  2 Hz (617 nm) paired with odour depressed CS+; the same pulses unpaired restored it, "but had no
  effect on the CS− odor responses"; no-LED controls showed no modulation (Fig. 5H–I; STAR Methods).
- Direction: DAN activation without odour returns depressed synapses **toward baseline**; it does not
  push undepressed (CS−) synapses above baseline in vivo with this dose.

### 1d. Plaçais et al. 2012 — Nature Neuroscience
- Title: Slow oscillations in two pairs of dopaminergic neurons gate long-term memory formation in
  Drosophila
- Nat Neurosci 15(4):592–599. DOI: 10.1038/nn.3055 · PMID 22366756 (no PMC)
- https://doi.org/10.1038/nn.3055 — read from the authors' institutional PDF
  https://www.bio.espci.fr/sites/www.bio.espci.fr/IMG/pdf/placaispreat2012.pdf (28 pp., text
  extracted; page images not rendered).
- Measurements: blocking Th-GAL4 or NP0047-GAL4 (V1 + MV1 + MP1) neurons with shibire^ts after
  one-cycle or 5× massed training increased 3-h / 24-h memory, and the extra memory was
  cold-shock-resistant (ARM) (Figs. 1a–d, 2f); brief TrpA1 overactivation immediately after
  conditioning "strongly decreased" 3-h memory, "leaving only labile memory", i.e. it removed ARM
  (Figs. 1e–f, 2g). Blocking the same neurons during the 8-min hot phase of each 15-min spaced ITI
  prevented LTM (Fig. 5; Online Methods). In naive flies MP1 and MV1 show large spontaneous calcium
  variations (average amplitude, n = 12, significantly above control neuropil and V1; Fig. 3b), sometimes
  rhythmic with f0 = 0.05, 0.10, 0.29 Hz in the three examples (Fig. 3e; Q = 2.5, 1.29, 0.97); massed
  training left only 4/11 flies oscillatory versus 9/11 after one cycle (P = 0.036; Fig. 4).
- Direction: ongoing MP1/MV1 activity **inhibits ARM consolidation** and gates LTM; again erasure of
  one memory form, not writing. The 0.05–0.3 Hz numbers are calcium-envelope oscillation frequencies,
  not spike rates.

### 1e. Aso & Rubin 2016 — eLife (γ1pedc, behaviour)
- Title: Dopaminergic neurons write and update memories with cell-type-specific rules
- eLife 5:e16135. DOI: 10.7554/eLife.16135 · PMID 27441388 · PMCID PMC4987137
- https://doi.org/10.7554/eLife.16135 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4987137/
- Read: full text (PMC), Figure 2 and 3 legends, Figure 2 and 3 images.
- Measurement (Fig. 3D, MB320C = PPL1-γ1pedc > CsChrimson): after one 60-s training (thirty 1-s
  pulses), unpaired activation of the same DAN (thirty 1-s pulses, no odour) a few minutes later reduced
  the conditioned response. Graphical estimate from Fig. 3D: immediate PI ≈ 0.6 → ≈ 0.2 after unpaired
  DAN activation (ratio Test2/Test1 ≈ 0.3, ***). Odour alone (Fig. 3C) reduced it only modestly
  (≈ 0.55 → ≈ 0.45, n.s. for MB320C). Text: "A second activation of the same DAN a few minutes after
  training in the absence of odor can almost completely abolish the conditioned response".
- Direction: DAN-alone → memory erasure in γ1pedc; the authors attribute it to "restoration of the
  response of the MBON to the odor", citing Cohn 2015.

### 1f. Cohn, Morantte & Ruta 2015 — Cell (what DAN-alone does to a non-depressed synapse)
- Title: Coordinated and Compartmentalized Neuromodulation Shapes Sensory Processing in Drosophila
- Cell 163(7):1742–1755. DOI: 10.1016/j.cell.2015.11.019 · PMID 26687359 · PMCID PMC4732734
- https://doi.org/10.1016/j.cell.2015.11.019 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4732734/
- Read: full text (PMC), Figure 6 and 7 legends, Figure 6 image.
- Measurements (γ4 compartment, brain explant, 58E02+ PAM DANs driven by P2X2 + ATP puff):
  activating DANs **alone** (unpaired, >45 s from KC stimulation) potentiated KC-evoked EPSCs in the γ4
  MBON — Fig. 6A graphical estimate ≈ 2 pA pre → ≈ 16 pA post (n = 5) — and KC-evoked GCaMP responses
  (Fig. 6B, ≈ 0.9 → ≈ 2.6 ΔF/F0, n = 6, graphical). Pairing DAN with KC stimulation (<500 ms) depressed
  the same synapses; interleaving produced reversible bidirectional plasticity (Fig. 7H–I). In vivo,
  "DAN activity fluctuated significantly even in the absence of overt stimulation" and tracked motor
  state; in the explant "basal fluctuations in DAN activity were greatly reduced" (Results). DopR2
  (DAMB) mutants/RNAi inverted the presynaptic Ca profile along KC axons (Fig. 5D–E); DopR1 had a subtler
  effect. Discussion: "tonic release of dopamine during ongoing behavior acts through this receptor
  [DopR2] to interfere with the maintenance of specific learned olfactory associations".
- Direction: prolonged DAN drive with no KC coincidence → **potentiation above baseline** (explant,
  γ4). The ATP-puff dose is not converted to a firing rate or pulse count in the paper.

### 1g. Handler et al. 2019 — Cell (the kernel paper's own DAN-alone controls)
- Title: Distinct Dopamine Receptor Pathways Underlie the Temporal Sensitivity of Associative Learning
- Cell 178(1):60–75.e19. DOI: 10.1016/j.cell.2019.05.040 · PMID 31230716 · PMCID PMC9012144
- https://doi.org/10.1016/j.cell.2019.05.040 · https://pmc.ncbi.nlm.nih.gov/articles/PMC9012144/
- Read: full text (PMC, figure numbers stripped in places; STAR Methods and supplementary legends
  present).
- Measurements: "light alone had a minimal effect on behavior" (Results, first section; Fig. S1);
  "interleaving forward pairing with either odor exposure or DAN activation alone was insufficient to
  drive the strong behavioral modulation observed with backward pairing" (Results; STAR Methods: 25 FP
  trials interleaved with 25 trials with DAN stimulation and odour omitted). Discussion: "the brief
  episodes of odor and dopaminergic reinforcement (1–2 sec) used in our study are insufficient to
  overwrite an olfactory association when presented independently". Extending the KC→DAN ISI to 6 s
  "resulted in minimal plasticity" (Results; Fig. 2). The same paragraph cites Cohn 2015 and Berry 2018
  for "stronger or more prolonged dopamine release in the absence of an odor" potentiating KC-MBON
  signaling.
- Stimulus doses used: in vivo 1-s LED (627 nm) per trial; explant DAN activation = five 100-ms ATP
  pulses (20-ms interval) or four 100-ms pulses (STAR Methods).

**Q1 synthesis.** Tonic PPL1 activity is real (Berry 2012/2015, Plaçais 2012, Huang 2024) and does
plastic work, but only in the erasing direction: minutes of elevated DAN activity restore depressed
synapses (Berry 2018), abolish γ1pedc memory (Aso & Rubin 2016) and remove ARM (Plaçais 2012);
tens of seconds of DAN drive in an explant potentiate above baseline (Cohn 2015); 1–2 s pulses alone
do nothing measurable to behaviour (Handler 2019). Blocking the tonic signal slows forgetting; it never
creates an association. Nothing in these papers reports that tonic firing at rest raises a naive
MBON's odour response above its normal level in vivo.

---

## Question 2 — Dose dependence of depression/potentiation on DAN activation strength

### 2a. Hige, Aso, Modi, Rubin & Turner 2015 — Neuron (γ1pedc, in vivo patch clamp)
- Title: Heterosynaptic Plasticity Underlies Aversive Olfactory Learning in Drosophila
- Neuron 88(5):985–998. DOI: 10.1016/j.neuron.2015.11.003 · PMID 26637800 · PMCID PMC4674068
- https://doi.org/10.1016/j.neuron.2015.11.003 · https://pmc.ncbi.nlm.nih.gov/articles/PMC4674068/
- Read: full text (PMC), Experimental Procedures.
- Doses and outcomes (MB320C > CsChrimson, single PPL1-γ1pedc; 1-ms pulses at 14.7 mW/mm²):
  | Protocol | CS+ effect | CS− effect | Where |
  |---|---|---|---|
  | 1-s odour + **four** 1-ms pulses at 2 Hz | spikes 118 ± 8.3 → 24 ± 7.4 (n = 7), ≈ 80 ± 5.7 % drop; EPSC charge −90 ± 3.7 % | 110 ± 11 → 83 ± 14 (≈ 27 ± 7.1 %) | Fig. 1D–F, Fig. 3D |
  | 1-s odour + **one** 1-ms pulse (0.8 s after onset) | "robust LTD", magnitude "only marginally less" than four pulses for overlapping odours | 20 ± 6.3 % | Fig. 7 |
  | 1-min odour + **120** pulses at 2 Hz | "similar, stimulus-specific suppression" | — | Fig. 1 supp. |
  | four pulses, odour starting 0.5 s after last pulse (backward) | no change | — | Fig. 2 |
  | same four-pulse protocol on PPL1-α′2α2 → MBON-α2sc | **no change**; 120-pulse 1-min protocol → robust LTD | — | Fig. 6 |
- Reading: at γ1pedc, depression is essentially saturated by a single DAN spike train coincident with
  KC activity (1 pulse ≈ 4 pulses ≈ 120 pulses); no threshold above one pulse is visible. Compartments
  differ: α2 needs ~30× more pulses. The single-cell driver evoked "reliable spike trains" per pulse
  (Fig. S2), so one light pulse is more than one DAN spike; the number of DAN spikes per pulse is not
  reported. The spontaneous MBON rate was subtracted but not reported.

### 2b. Aso & Rubin 2016 — eLife (γ1pedc, behaviour, training length)
- Citation as in 1e. Read: full text, Fig. 2 legend and image.
- Fig. 2B (MB320C): 60-s odour + thirty 1-s pulses vs 10-s odour + three 1-s pulses. Graphical
  estimate: PI ≈ 0.6 vs ≈ 0.45, ratio short/long ≈ 0.75, difference **n.s.** for MB320C, whereas the
  three PAM drivers showed significant gains with the longer training (ratios ≈ 0.4–0.5). Text: PPL1-γ1pedc
  "activation resulted in robust immediate memory acquisition after a single round of training, but its
  activation failed to induce 4-day memory even after extensive spaced training" (Fig. 2C).
- Fig. 2 supp. 4 (ISI curves; not inspected here): aversive memory for γ1pedc stimulation within a 30-s
  window after odour onset; appetitive memory when DAN precedes odour by 20–60 s (Results, text).

### 2c. Aso et al. 2019 — eLife (γ1pedc, graded training amount)
- Title: Nitric oxide acts as a cotransmitter in a subset of dopaminergic neurons to diversify memory
  dynamics
- eLife 8:e49257. DOI: 10.7554/eLife.49257 · PMID 31724947 · PMCID PMC6948953
- https://doi.org/10.7554/eLife.49257 · https://pmc.ncbi.nlm.nih.gov/articles/PMC6948953/
- Read: full text (PMC), Fig. 6 legend and image.
- Fig. 6B, wild type, PPL1-γ1pedc (VT045661-LexA > CsChrimson), immediate memory (graphical
  estimates of medians): naive ≈ 0 (n.s.); 1 × 10 s ≈ −0.15 (*); 1 × 1 min ≈ −0.45; 3 × 1 min ≈ −0.5;
  10 × 1 min spaced ≈ −0.55 (all ***). Text: "PPL1-γ1pedc activation as brief as 10 s can induce
  significant negative-valence memory". In a TH (dopamine-null) background the same protocols gave
  positive-valence NO-dependent memory that needed ≥ 1 min and grew with 3× and 10× training
  (Fig. 6B right, 6E). Discussion: "Activation of NOS may require stronger or more prolonged DAN
  activation than does dopamine release" — stated as a hypothesis, not measured.
- Reading: behavioural depression in γ1pedc is graded over the first ~1 min of pairing and saturates;
  the NO-dependent opposite-valence component has a higher dose requirement.

### 2d. Handler et al. 2019 — Cell (dose held fixed; timing varied)
- Citation as in 1g. Read: full text.
- The paper does not vary pulse number or intensity. It shows that forward and backward pairing
  "evoked equivalent" DAN axonal calcium, VMAT-pHluorin and GRAB-DA signals (Results; Figs. 4 and S4),
  so the sign of plasticity there is set by timing at constant dose. cAMP was "produced under all
  conditioning parameters" and maximal at synchrony; ER-calcium (Gαq) was maximal when DAN preceded
  KC (Figs. 5–6). Dopamine concentration was not measured in molar units (GRAB-DA ΔF/F only).

### 2e. Cohn 2015 and Berry 2018 — dose in the DAN-alone direction
- Cohn 2015 (1f): a single ATP puff onto P2X2-DANs, unpaired, potentiated γ4 EPSCs ≈ 8-fold
  (graphical; n = 5). No dose series.
- Berry 2018 (1c): 6 × 1-ms pulses at 2 Hz unpaired restored a fully depressed CS+ response; 12 × 150 V
  shocks restored a 45-V-trained trace but not a 90-V-trained trace (Fig. 3) — i.e. the erasing dose
  needed scales with the depth/strength of the prior depression.

### 2f. Yamada et al. 2023 — eLife (checked; no γ1pedc dose data)
- Title: Hierarchical architecture of dopaminergic circuits enables second-order conditioning in
  Drosophila
- eLife 12:e79042. DOI: 10.7554/eLife.79042 · PMID 36692262 · PMCID PMC9937650
- https://doi.org/10.7554/eLife.79042 · https://pmc.ncbi.nlm.nih.gov/articles/PMC9937650/
- Read: full text (PMC). Content relevant here: PAM-α1 pairing used 1-min odour + 120 × 1-ms pulses at
  2 Hz (17 mW/mm²) and produced odour-specific depression in MBON-α1 (Fig. 3 supp. 2); first-order
  sugar training of 0, 2, 5 min gave graded second-order memory (Fig. 1); SMP108 activation evoked
  "very weak response, if any" in PPL1-γ1pedc GRAB-DA (Fig. 6). **No pulse-number or rate series for
  γ1pedc.**

### 2g. Threshold?
- No paper in this set reports a DAN dose below which coincident KC+DAN activity produces no
  depression at γ1pedc: the smallest tested (one 1-ms light pulse, Hige Fig. 7; 10-s pairing, Aso 2019
  Fig. 6B) already produced robust plasticity. The lower bound of the dose-response curve is
  **unmeasured** in units of DAN spikes.
- For DAN-alone potentiation/restoration, the smallest effective dose reported is 6 × 1-ms pulses at
  2 Hz over 3 s (Berry 2018, γ2α′1, on a depressed synapse). Handler's 1–2 s pulses did not erode a
  memory behaviourally (but were tested only interleaved with forward pairings).

---

## Question 3 — Receptor pharmacology: Dop1R1 (dDA1) vs Dop1R2 (DAMB)

### 3a. Himmelreich et al. 2017 — Cell Reports (the only side-by-side EC50 set)
- Title: Dopamine Receptor DAMB Signals via Gq to Mediate Forgetting in Drosophila
- Cell Rep 21(8):2074–2081. DOI: 10.1016/j.celrep.2017.10.108 · PMID 29166600 · PMCID PMC6168074
- https://doi.org/10.1016/j.celrep.2017.10.108 · https://pmc.ncbi.nlm.nih.gov/articles/PMC6168074/
- Read: full text (PMC).
- Assay: HEK293T/17 cells, BRET G-protein activation (Venus-Gβγ / masGRK3ct-Nluc) with *Drosophila*
  Gα subunits titrated to stoichiometric heterotrimers; GloSensor cAMP and CalfluxVTN Ca readouts.
- Values (Results, "Damb-GαqG is a high sensitivity dopamine detector", Fig. 3):
  | Receptor–G protein | Dopamine EC50 |
  |---|---|
  | **Damb (Dop1R2) – GαqG** | **56.7 ± 7.7 nM** |
  | dDA1 (Dop1R1) – GαsA | 0.61 ± 0.07 µM |
  | Damb – GαsA | 7.37 ± 0.69 µM |
  Damb→GαqG activation rate 2.71 ± 0.04 s⁻¹ vs Damb→GαsA 0.46 ± 0.01 s⁻¹ (5-fold), amplitude 6-fold
  higher. dDA1 activates GαsA but not GαqG. Both receptors raise cAMP; dDA1 more than Damb (Fig. 1).
  Gαq RNAi in adult MB neurons increased 3-h and 4.5-h memory (~30 %) with no effect on acquisition
  (Figs. 4–5).
- Authors' model (Discussion): strong DA release during shock drives both dDA1/cAMP and Damb/Ca;
  "Forgetting occurs from weaker DA release after acquisition through restricted Damb/Gαq/Ca
  signaling"; Damb→Gs coupling at high DA explains the small acquisition defect of Damb mutants.
- Answer to "which needs more dopamine": **Dop1R2/Gq is ~10× more dopamine-sensitive than
  Dop1R1/Gs** (57 nM vs 610 nM). If Dop1R2 → potentiation (Handler) and Dop1R1 → depression, then
  potentiation is the *low*-dopamine pathway and depression the *high*-dopamine pathway, the reverse of
  a "potentiation needs more dopamine" assumption.

### 3b. Sugamori et al. 1995 — FEBS Letters (dDA1 cloning)
- Title: A primordial dopamine D1-like adenylyl cyclase-linked receptor from Drosophila melanogaster
  displaying poor affinity for benzazepines
- FEBS Lett 362(2):131–138. DOI: 10.1016/0014-5793(95)00224-W · PMID 7720859
- https://doi.org/10.1016/0014-5793(95)00224-W
- Read: abstract only (PubMed record; no open full text found).
- Value: dDA1 in Sf9 or COS-7 cells, cAMP accumulation, **EC50 ≈ 300 nM** for dopamine (6,7-ADTN
  ≈ 500 nM); antagonists (+)-butaclamol Kb ≈ 125 nM, SCH-23390 ≈ 230 nM. Consistent in order of
  magnitude with Himmelreich's 0.61 µM.

### 3c. Han, Millar, Grotewiel & Davis 1996 — Neuron (DAMB cloning)
- Title: DAMB, a novel dopamine receptor expressed specifically in Drosophila mushroom bodies
- Neuron 16(6):1127–1135. DOI: 10.1016/S0896-6273(00)80139-7 · PMID 8663989
- https://doi.org/10.1016/S0896-6273(00)80139-7
- Read: abstract only. cell.com full-text page returned HTTP 403; no PMC copy. The abstract reports
  that DAMB mediates dopamine-induced cAMP increases and co-localizes with rutabaga adenylyl cyclase;
  **any EC50 in the full text is unresolved here.**

### 3d. Feng et al. 1996 — J Neurosci (DopR99B = DAMB/Dop1R2)
- Title: Cloning and functional characterization of a novel dopamine receptor from Drosophila
  melanogaster
- J Neurosci 16(12):3925–3933. DOI: 10.1523/JNEUROSCI.16-12-03925.1996 · PMID 8656286 · PMCID
  PMC6578617 (PMC record carries the abstract only; body text empty)
- https://doi.org/10.1523/JNEUROSCI.16-12-03925.1996
- Read: abstract only (the jneurosci.org PDF request returned an HTML page, not a PDF). Abstract: in
  Xenopus oocytes, dopamine raised intracellular Ca (Ca-dependent Cl current) *and* cAMP; agonist rank
  dopamine > norepinephrine > epinephrine > tyramine; octopamine and 5-HT inactive below 100 µM.
  **Potency values unresolved here.** The dual Ca/cAMP coupling matches Himmelreich.

### 3e. Handler 2019 receptor assignments (for completeness)
- In DopR1 mutants forward-pairing depression and cAMP-linked plasticity were lost; in DopR2 mutants
  backward-pairing potentiation and ER-calcium release were lost; the Gαq inhibitor YM-254890 (10 µM)
  blocked ER-Ca release during backward pairing and the potentiation (Results; Figs. 5–7, S5–S6).
  Handler cites "DopR1 and DopR2 exhibit different sensitivities to dopamine" (refs stripped in PMC
  text; Sugamori 1995 and Himmelreich 2017 are the sources that report such values) and then shows the
  forward/backward doses were equal, so sensitivity differences were *not* the sign-selector in their
  experiment.

### 3f. Sabandal, Berry & Davis 2021 — Nature (context only)
- Title: Dopamine-based mechanism for transient forgetting. Nature 591(7850):426–430.
  DOI: 10.1038/s41586-020-03154-y · PMID 33473212 · PMCID PMC8522469
- Read: abstract only. A single DAN transiently suppresses retrieval via a dopamine receptor restricted
  to one axonal compartment; not used for numbers here.

---

## Question 4 — PPL1-γ1pedc firing: baseline, shock-evoked, odour-evoked

### Huang et al. 2024 — Nature
- Title: Dopamine-mediated interactions between short- and long-term memory dynamics
- Nature 634(8036):1141–1149. DOI: 10.1038/s41586-024-07819-w · PMID 39038490 · PMCID PMC11525173
- https://doi.org/10.1038/s41586-024-07819-w · https://pmc.ncbi.nlm.nih.gov/articles/PMC11525173/
- Read: full text (PMC), Fig. 1 and Fig. 2 legends, Fig. 2 image. Per-fly numbers below are from the
  publisher Source Data workbooks as already transcribed in
  docs/research/2026-09-14-dan-resting-rate.md (that note is the provenance for the exact values;
  this note adds the time-course reading from the Fig. 2a image).
- Preparation: in vivo, head-fixed on trackball, 1-kHz optical voltage imaging (pAce) of PPL1-DAN
  axons in their MB compartments; 20 flies per cell type for spontaneous rate.
- Values:
  | Quantity | PPL1-γ1pedc | Source |
  |---|---|---|
  | spontaneous rate | **20.09 ± 0.96 spikes/s** (mean ± s.e.m., n = 20; per-fly 12.3–26.6) | Fig. 1d Source Data |
  | pre-shock baseline (shock cohort) | 22.29 ± 1.96 spikes/s (n = 12) | Fig. 2d Source Data |
  | during 200-ms shock pulse | **50.14 ± 4.34 spikes/s** | Fig. 2d Source Data |
  | during 5-s sucrose | 13.20 ± 1.24 (baseline 17.00 ± 2.13; n = 10) | Fig. 2e Source Data |
- Shock time course (Fig. 2a, trial-averaged rate; 200-ms scale bar; graphical): the rate rises at
  shock onset, peaks near the end of the 200-ms pulse, and falls back to baseline within roughly
  100–200 ms of offset with a brief dip below baseline ("decreased after shock offset", Results). The
  shock protocol was 3 pulses per fly spaced 1.8 s; in conditioning, 16 × 200-ms, 20 V pulses at 2-s
  spacing across a 30-s odour (Methods). So the shock-evoked excursion is ~2.5× baseline and lasts
  about as long as the pulse; there is no reported seconds-long tail.
- Odour-evoked: PPL1-γ1pedc spiking is *bidirectionally* modulated by odour according to innate
  valence — attractive odours decrease it, repulsive odours increase it (Fig. 2c, 2g–i; Extended Data
  Figs. 5–7). The paper reports these as changes in spike rate with colour scale ±20 spikes/s (Fig. 2c);
  per-odour numeric values for γ1pedc were not extracted — **unresolved** here. After conditioning,
  "PPL1-γ1pedc consistently exhibited CS+-evoked spiking decreases" (attractive CS+), with diminished
  amplitude at 5 min but not 1 h; spontaneous DAN spiking was unaffected by conditioning (Results).
- Attractive-odour pairing: "Attractive odours reduced shock-evoked spiking, but repulsive odours did
  the opposite ... PPL1-γ1pedc behaved similarly" (Results; Extended Data Fig. 8) — linear summation.

Supporting rate context (from the resting-rate note, verified there): Feng et al. 2021 (iScience,
DOI 10.1016/j.isci.2021.103506) cell-attached recordings in an isolated brain give ≈ 2 Hz for
PPL1-γ1pedc (graphical), i.e. the 20 Hz in vivo rate is largely behavioural/arousal drive, consistent
with Berry 2015 and Cohn 2015.

Other sources checked for Q4 (metadata/abstract only, no rates in Hz): Zolin et al. 2021, Nat Neurosci
24:1555–1566, DOI 10.1038/s41593-021-00929-y, PMID 34697455 (ongoing motor-correlated DAN activity is
translated to ongoing dopamine release, GRAB-DA); Siju et al. 2020, Curr Biol 30:2104–2115,
DOI 10.1016/j.cub.2020.04.037, PMID 32386530 (population ΔF/F only).

---

## What the measurements support, and what remains unmeasured

The data support a mapping in which the *sign* of plasticity is set by KC–DAN coincidence and the
*magnitude* by DAN dose, with different receptor sensitivities on the two arms — not a per-spike kernel
with a fixed net-positive integral:

1. **Coincident KC + DAN → depression, saturating at very low DAN dose.** At γ1pedc one 1-ms light
   pulse (an unknown but small number of DAN spikes) coincident with a 1-s odour depresses the MBON
   response by ~80 % (Hige 2015 Fig. 7, Fig. 1); four pulses and 120 pulses give the same. Behaviourally,
   depression grows from a 10-s to a 1-min pairing and then saturates (Aso 2019 Fig. 6B; Aso & Rubin
   2016 Fig. 2B). Depression is Dop1R1/Gs/cAMP-dependent (Handler 2019), and Dop1R1 has the *lower*
   dopamine affinity (EC50 ≈ 0.3–0.6 µM; Sugamori 1995, Himmelreich 2017) — so it needs the phasic,
   shock-level release (γ1pedc goes from ~20 to ~50 spikes/s only for the duration of a shock pulse;
   Huang 2024 Fig. 2a,d).
2. **DAN without coincident KC input → movement toward, and above, baseline; needs sustained drive.**
   1–2 s of DAN activity alone does nothing detectable (Handler 2019); 3 s of 2-Hz pulses restores a
   fully depressed synapse (Berry 2018); 30 × 1-s pulses erase γ1pedc memory (Aso & Rubin 2016);
   5–20 min of TrpA1 drive abolishes memory (Berry 2012); an ATP puff in an explant potentiates
   ~8-fold above baseline (Cohn 2015). This arm is Dop1R2/Gq-dependent (Handler 2019; Berry 2012;
   Himmelreich 2017; Cohn 2015), and Dop1R2→Gq is the *high-affinity* detector (EC50 ≈ 57 nM), which is
   exactly why tonic ~20 Hz firing can drive it. Its effect in vivo is a slow decay of learned
   depression (γ compartment plasticity time constant ≈ 30 min in Huang 2024's model fit, Results;
   memory gone by 24 h in Aso & Rubin 2016 Fig. 3B) rather than an overt potentiation of untrained
   synapses — Berry 2018 saw no change in CS− responses, and Huang 2024 saw no learning-induced change in
   spontaneous DAN spiking to explain the decay.
3. **Therefore**: applying the Handler kernel per DAN spike with a net-positive integral makes tonic
   firing do in seconds what the data say takes minutes and is bounded at baseline in vivo. A
   data-consistent alternative separates the arms: a Gs/cAMP coincidence term gated by KC activity and
   driven by DAN rate above baseline (saturating quickly), and a Gq term driven by *total* dopamine (tonic
   plus phasic, ~10× more sensitive) that relaxes weights toward their pre-learning value with a
   ~30-min in vivo time constant and only exceeds baseline under sustained supra-tonic drive.

**Unmeasured / unresolved:**
- No paper varies PPL1-γ1pedc *firing rate* (spikes/s) or *number of DAN spikes* and measures plasticity
  magnitude; all doses are light pulses, ATP puffs, or minutes of TrpA1. DAN spikes per 1-ms light pulse
  are not reported (Hige 2015 Fig. S2 shows "reliable spike trains").
- No lower threshold for coincident depression was found — the smallest tested dose already worked.
- No extracellular dopamine concentration at the γ1 compartment for tonic vs shock-evoked release
  (GRAB-DA gives ΔF/F only, Handler 2019, Yamada 2023, Zolin 2021), so the EC50s cannot yet be placed on
  the in vivo rate axis.
- Whether tonic γ1pedc firing in a naive fly produces above-baseline potentiation in vivo (as Cohn saw in
  an explant for γ4) is untested; Berry 2018's CS− result argues against it at γ2α′1.
- Han 1996 and Feng 1996 full texts were not accessible in this session (HTTP 403 / HTML instead of
  PDF), so DAMB EC50s from the original cloning papers are unresolved; the only quantitative
  side-by-side comparison is Himmelreich 2017.
- Huang 2024 per-odour γ1pedc rate changes (Fig. 2c) were not extracted numerically.
- Placais 2012 was read from text extraction of the authors' PDF; the Fig. 1e/2g TrpA1 "brief"
  overactivation duration was not located in the extracted text (Online Methods give 31 °C timing for
  the ITI blockade, 8 min per cycle).
