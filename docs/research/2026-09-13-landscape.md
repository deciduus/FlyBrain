# Landscape survey: reusable pieces we may be missing

September 13, 2026. Source survey only; no simulation was run and no other
file was changed. Every DOI below was resolved through PubMed metadata or the
Crossref registry during this survey; full texts marked "read" were retrieved
from PubMed Central. Values quoted from figures are marked graphical.
Unverified items are marked unresolved. Branch tags follow
[research-branches.md](../research-branches.md): [B1 biomimetic controller],
[B2 transfer to tools], [B3 alien scientist], [INFRA].

Fit test used throughout: does the piece drive the retained MaleCNS graph
through a declared sensory door or a measured parameter, without a hand-coded
behavior or a hidden state the organism cannot sense? "Hidden machinery" means
a trained policy, decoder or scripted response that would supply the claimed
competence.

## 1. Vision

| Item | Provides | License / access | Fit | Rec. |
| --- | --- | --- | --- | --- |
| Lappalainen et al. 2024, *Nature* 634:1132, [10.1038/s41586-024-07939-3](https://doi.org/10.1038/s41586-024-07939-3) (flyvis; PMC11525180) [B1][INFRA] | Connectome-constrained optic-lobe model (FlyWire/hemibrain optic lobe, 64 cell types), trained on optic-flow tasks; released ensembles; per-type predicted responses (ON/OFF, T4/T5 direction) | Code MIT; releases v1.1.2 (Dec 10 2024), v1.1.3 (Mar 7 2025), v1.2.0 (Aug 6 2025, "precomputed response normalization constants"); checkpoint data terms not stated on release page | Our graph already contains the optic lobe, so flyvis is a comparator, not a plug-in; its trained parameters are model artifacts. Its stimulus set (flashes, moving edges, gratings) and per-type response summaries are reusable validation targets for our retained L1–L3, Mi1, T4/T5 | Adapt (stimuli and targets); do not stack |
| Nern et al. 2025, *Nature* 641:1225, [10.1038/s41586-025-08746-0](https://doi.org/10.1038/s41586-025-08746-0) (PMC12119369) [B1] | Male optic-lobe inventory: cell types, counts, columns; identifies our R1–R6/lamina/T4–T5 targets | Data CC BY (MaleCNS); analysis code GPL-3.0 | Anatomy only; no transduction | Cite; use type labels |
| Zhao et al. 2025, *Nature*, [10.1038/s41586-025-09276-5](https://doi.org/10.1038/s41586-025-09276-5) [B1] | Per-facet viewing directions (1,709 facets) from whole-head micro-CT; already fetched in [compound-eye calibration](2026-09-13-compound-eye-calibration.md) | Raw Figshare CC BY 4.0; derived RData GPL-3.0 | Replaces the 157-degree camera FOV with measured rays; needs a declared rigid head registration | Adopt (geometry) |
| Juusola and Hardie 2001, *J Gen Physiol* 117:3 and 117:27, [10.1085/jgp.117.1.3](https://doi.org/10.1085/jgp.117.1.3), [10.1085/jgp.117.1.27](https://doi.org/10.1085/jgp.117.1.27) (PMC2232468, PMC2232470) [B1] | In vivo R1–R6 intracellular responses to light steps and white-noise: linear impulse responses, gain and bandwidth across five log units of adaptation at 25 C | Open on PMC | Direct replacement for the uncalibrated `30 L/(0.02+L)` drive and the 10 ms low-pass: a measured adapting temporal filter per photoreceptor. Graded output must still be converted to a LIF current by a declared rule | Adopt (filter shape, gain-vs-background); values to be read from Figs, graphical |
| Gonzalez-Bellido et al. 2011, [10.1073/pnas.1014438108](https://doi.org/10.1073/pnas.1014438108) [B1] | 8.23-degree acceptance angle (near-dark) | Publisher | Acceptance kernel width, adaptation-dependent | Adopt as declared assumption |
| Creamer, Mano, Clark 2018, *Neuron* 100:1460, [10.1016/j.neuron.2018.10.028](https://doi.org/10.1016/j.neuron.2018.10.028) (PMC6405217) [B1] | Walking flies slow to visual motion; T4/T5 contributions to speed and turning; quantified gains | PMC | Behavioral target reachable through our retained optic lobe; no hand-coded rule needed | Adopt as validation target |

Not found: a published MaleCNS optic-lobe *simulation* with physiology comparison. A December 2025 arXiv preprint (Xie et al., arXiv:2512.06934, "Visual Function Profiles via Multi-Path Aggregation", submitted Dec 7 2025) predicts per-neuron ON/OFF and direction preference from connectome path sums (Pearson 0.84 claimed); no code seen, not peer reviewed. Cite only.

## 2. Mechanosensation and proprioception

| Item | Provides | License / access | Fit | Rec. |
| --- | --- | --- | --- | --- |
| Wang-Chen et al. 2024, *Nat Methods* 21:2353, [10.1038/s41592-024-02497-y](https://doi.org/10.1038/s41592-024-02497-y) [B1][INFRA] | NeuroMechFly v2: joint angles, actuator and contact forces, adhesion, hex-retina vision, odor sampling at antennae and palps | Apache-2.0; FlyGym 2.x (2026) rewrite, see section 7 | Already our body; its observation dict is the raw material for declared afferent doors; its CPG and RL controllers are engineered and must stay visible | Adopt (interfaces) |
| Lobato-Rios et al. 2022, *Nat Methods* 19:620, [10.1038/s41592-022-01466-7](https://doi.org/10.1038/s41592-022-01466-7) [INFRA] | v1 body; kinematic replay and morphology provenance | Apache-2.0 | Provenance only | Cite |
| Mamiya, Gurung, Tuthill 2018, *Neuron* 100:636, [10.1016/j.neuron.2018.09.009](https://doi.org/10.1016/j.neuron.2018.09.009) (PMC6481666) [B1] | FeCO claw (position), club (vibration/movement), hook (direction) encoding; already the basis of [body afferents](2026-09-13-body-afferents-spec.md) | PMC | Declared | Adopted |
| Pratt et al. 2026, *Nat Commun* 17, [10.1038/s41467-026-69333-z](https://doi.org/10.1038/s41467-026-69333-z) (PMC13009157; preprint 10.1101/2025.05.15.654260) [B1] | "Proprioceptive limit detectors" in the leg: joint-limit-tuned sensory neurons with connectome identities | Open access | Gives the joint-excursion reference our spec said was missing for hair plates and limit detectors; may allow a rule for the unmapped "leg" subclass | Adapt (read thresholds) |
| Lesser et al. 2026, *eLife* 14, [10.7554/eLife.107867](https://doi.org/10.7554/eLife.107867) (PMC12975126) [B1] | Wing proprioceptors (campaniform, chordotonal) anatomy and central connectivity | Open access | Wing afferent identities for when FlyGym exposes wing joints (none today) | Cite; adopt later |
| Azevedo et al. 2024, *Nature* 631:360, [10.1038/s41586-024-07389-x](https://doi.org/10.1038/s41586-024-07389-x) (PMC11348827) [B1] | Female VNC connectome; sensory and motor neuron annotation conventions used in MANC/MaleCNS | CC BY | Names for our SNpp/SApp labels | Cite |
| Dickerson, de Souza, Huda, Dickinson 2019, *Curr Biol* 29:3517, [10.1016/j.cub.2019.08.065](https://doi.org/10.1016/j.cub.2019.08.065) (PMC7307274) [B1] | Haltere as an actively driven gyroscope; haltere campaniform feedback timing relative to wing stroke | PMC | Only usable once halteres move in the body; none of FlyGym's haltere segments are jointed | Cite only |
| Pratt et al. 2017, *Proc R Soc B* 284, [10.1098/rspb.2017.0969](https://doi.org/10.1098/rspb.2017.0969) (PMC5597827) [B1] | Wing campaniform sensilla encode wing strain; dual sensory-motor role | PMC | Same gating as above | Cite only |
| Braun et al. 2024, *Nature* 630:686, [10.1038/s41586-024-07523-9](https://doi.org/10.1038/s41586-024-07523-9) (PMC11186778) [B1][B2] | Descending neuron population recruitment for command-like DNs (DNp09, aDN2, MDN); measured population statistics | PMC | Validation target for our neural-to-gait adapter: which DNs co-activate, not a decoder | Adapt as target |
| Stürner et al. 2025, *Nature* 643:158, [10.1038/s41586-025-08925-z](https://doi.org/10.1038/s41586-025-08925-z) (PMC12222017) [B1] | Comparative DN/AN typing across connectomes | CC BY | DN naming for MaleCNS readouts | Cite |

## 3. Taste

| Item | Provides | License / access | Fit | Rec. |
| --- | --- | --- | --- | --- |
| Shiu et al. 2024, *Nature* 634:210, [10.1038/s41586-024-07763-9](https://doi.org/10.1038/s41586-024-07763-9) (PMC11446845, read) [B1][INFRA] | Sugar GRN activation 10–200 Hz Poisson; 30 trials of 1,000 ms; 45 neurons respond at 10 Hz, 455 at 200 Hz; MN9 in 100 percent of runs vs 1 of 100 with shuffled weights; bitter (Gr66a) and water/Ir94e protocols; code [philshiu/Drosophila_brain_model](https://github.com/philshiu/Drosophila_brain_model) (MIT, Brian2, FlyWire 630/783 parquet, `sez_neurons.pickle`) | MIT code; FlyWire data CC BY-NC 4.0 | Protocol transfers directly to our MaleCNS GRNs by annotation class; but GRN IDs are FlyWire IDs, so we must select MaleCNS gustatory cells by annotation (`class` gustatory, `type` Gr64f/Gr66a where present), not by copied IDs | Adopt (protocol); map IDs by rule |
| Sterne et al. 2021, *eLife* 10:e71679, [10.7554/eLife.71679](https://doi.org/10.7554/eLife.71679) (PMC8445619) [B1] | SEZ cell-type classification and split-GAL4 lines; second-order taste neurons | Open access | Names for readouts between GRN and MN9 | Cite |
| Engert et al. 2022, *eLife* 11:e78110, [10.7554/eLife.78110](https://doi.org/10.7554/eLife.78110) (Crossref-verified) [B1] | GRN projections segregated by modality (sugar, bitter, water, IR) and connectivity in the FAFB EM volume | Open access | Gives the modality labels behind Shiu's sugar/bitter sets; check whether MaleCNS annotations carry the same modality field | Adapt |

Our repo already carries a `sugar` boolean in `flybrain/brain_probe.py`; the
survey did not open the annotation file, so the count of MaleCNS gustatory
cells and their modality labels is unresolved here.

## 4. Learning

**Measured timing rules.** Handler et al. 2019, *Cell* 178:60,
[10.1016/j.cell.2019.05.040](https://doi.org/10.1016/j.cell.2019.05.040)
(PMC9012144, read) [B1]: in the γ4 compartment, a single forward pairing
(KC before DAN) depresses KC-to-MBON signaling; backward pairing (DAN before
KC) potentiates it; both reverse in one trial; extending the KC–DAN interval to
6 s gives minimal plasticity; behavior switches valence with shifts of "a few
hundred milliseconds"; in the tethered-shock protocol forward ISI was odor 500
ms before shock and backward was shock 3 s before odor. cAMP (DopR1, Gαs) rises
in both orders; ER calcium (DopR2, Gαq) only in backward pairing; DopR1 mutants
lose forward depression, DopR2 mutants depress in both orders. The published
plasticity-vs-ISI curve is a figure (graphical). Hige et al. 2015, *Neuron*
88:985, [10.1016/j.neuron.2015.11.003](https://doi.org/10.1016/j.neuron.2015.11.003)
(PMC4674068): pairing odor with DAN activation depresses the paired odor's
MBON-α2sc/γ1pedc response, odor-specific, within the compartment. Cohn,
Morantte, Ruta 2015, *Cell* 163:1742,
[10.1016/j.cell.2015.11.019](https://doi.org/10.1016/j.cell.2015.11.019)
(PMC4732734, read): DAN activation alone potentiates KC–MBON EPSCs; DAN paired
within less than 500 ms of KC stimulation depresses; unpaired means more than 45 s.
Aso et al. 2014, *eLife* 3:e04577,
[10.7554/eLife.04577](https://doi.org/10.7554/eLife.04577) (PMC4273437): 15
compartments, 21 MBON types, 20 DAN types; PPL1-γ1pedc is the aversive teacher
for our MBON11 (MBON-γ1pedc) compartment.

**Are DAN odor responses documented? Yes.** Riemensperger et al. 2005, *Curr
Biol* 15:1953, [10.1016/j.cub.2005.09.042](https://doi.org/10.1016/j.cub.2005.09.042):
DANs respond to odor before training and the odor response is prolonged after
pairing. Mao and Davis 2009, *Front Neural Circuits* 3:5,
[10.3389/neuro.04.005.2009](https://doi.org/10.3389/neuro.04.005.2009)
(PMC2708966): PPL1 and PAM DANs show calcium responses to odor and to shock.
Cohn 2015 (above): DAN activity fluctuates with motor state; flailing raises
γ2/γ3 DANs; odor disrupts baseline DAN correlations. Siju et al. 2020, *Curr
Biol* 30:2104, [10.1016/j.cub.2020.04.037](https://doi.org/10.1016/j.cub.2020.04.037):
population coding of valence and state in DANs including odor responses. Zolin
et al. 2021, *Nat Neurosci* 24:1555,
[10.1038/s41593-021-00929-y](https://doi.org/10.1038/s41593-021-00929-y)
(PMC8556349): DANs encode movement context-dependently. Berry et al. 2012,
*Neuron* 74:530, [10.1016/j.neuron.2012.04.007](https://doi.org/10.1016/j.neuron.2012.04.007)
and 2018, *Cell Rep* 25:651, [10.1016/j.celrep.2018.09.051](https://doi.org/10.1016/j.celrep.2018.09.051):
ongoing DAN activity drives forgetting. Consequence for our rule: an
odor-evoked PPL1-γ1pedc response is physiological, so baseline teacher spikes
should not be zeroed; the measured rule is order-dependent (Handler) and
magnitude-dependent (Cohn: DAN alone potentiates, paired depresses). A rule
that counts every teacher spike as depression is not what was measured.
Whether the model's PPL101 rate (25–40 spikes per odor) is in the measured
range is unresolved: the cited responses are calcium signals without spike
rates.

**Models with code.**

| Item | Provides | License | Fit | Rec. |
| --- | --- | --- | --- | --- |
| Jiang and Litwin-Kumar 2021, *PLoS Comput Biol* 17:e1009205, [10.1371/journal.pcbi.1009205](https://doi.org/10.1371/journal.pcbi.1009205) (PMC8354444) [B1] | Hemibrain-constrained MB model; DAN heterogeneity; KC–MBON plasticity rule with DAN and KC eligibility | CC BY; code per paper | Rate model; rule form (eligibility trace × DAN) is portable; parameters fitted, not measured | Adapt (rule form) |
| Bennett, Philippides, Nowotny 2021, *Nat Commun* 12:2569, [10.1038/s41467-021-22592-4](https://doi.org/10.1038/s41467-021-22592-4) (PMC8105414) [B1][B3] | MB model with reward-prediction-error via MBON-to-DAN feedback; timing-dependent rule; code released | CC BY | Uses the anatomical MBON→DAN loop we have in the graph; hand-built compartments | Adapt (test whether our graph's MBON→DAN edges produce prediction error) |
| Gkanias et al. 2022, *eLife* 11:e75611, [10.7554/eLife.75611](https://doi.org/10.7554/eLife.75611) (PMC8975552) [B1] | "Incentive circuit": 6 DANs, 6 MBONs; dopaminergic plasticity rule reproduces 12 behavioral protocols; Python code | CC BY | Rule is `dw ∝ DAN × (KC − w)`-type; declared but not measured | Adapt (protocol set as tests) |
| Jürgensen et al. 2024, *iScience* 27:108640, [10.1016/j.isci.2023.108640](https://doi.org/10.1016/j.isci.2023.108640) (PMC10824792) [B1] | Spiking larval MB with prediction error and conditioned behavior; and Jürgensen 2024, *Front Physiol*, [10.3389/fphys.2023.1326307](https://doi.org/10.3389/fphys.2023.1326307) second-order conditioning motifs | CC BY | Spiking, closest to our proxy; larval circuit | Adapt (spiking rule implementation) |
| Boehm et al. 2022, *eLife* 11:e77643, [10.7554/eLife.77643](https://doi.org/10.7554/eLife.77643) (PMC9536836) [B1] | Dopamine-gated learning circuit; state-dependent | CC BY | Evidence | Cite |

## 5. Whole-brain dynamics

| Item | Provides | License | Fit | Rec. |
| --- | --- | --- | --- | --- |
| Shiu 2024 (above, read) [B1][INFRA] | Method: baseline 0 Hz for every neuron; single free parameter w = 0.275 mV per synapse; delay 1.8 ms; τ_syn 5 ms; refractory 2.2 ms; no adaptation, no depression; stability comes from silence at rest plus the fitted w, not from an E/I mechanism; no runaway is reported because inputs are brief Poisson drives on small sets | MIT code | Our proxy is this model with MaleCNS edges; our ignition finding shows w is not stable under ORN-scale input; their paper does not test that regime | Cite; our depression/adaptation additions are the departure |
| Lin et al. 2024, *Nature* 634:153 (PMID 39358527), [10.1038/s41586-024-07968-y](https://doi.org/10.1038/s41586-024-07968-y) (PMC11446825) [B1][INFRA] | FlyWire network statistics: rich club, 4.4 percent of neurons; excitatory/inhibitory proportions; feedback loops | CC BY | Structural E/I ratio per region is a checkable property of our MaleCNS graph | Adapt (compute same statistics on MaleCNS) |
| Pospisil et al. 2024, *Nature* 634:201, [10.1038/s41586-024-07982-0](https://doi.org/10.1038/s41586-024-07982-0) (PMC11446844) [B1] | Linear dynamical "effectome": eigenmodes of the connectome; predicts which perturbations propagate | CC BY | A linear stability reference: dominant eigenvalues predict runaway directions; can be computed on our signed MaleCNS matrix | Adapt |
| Dorkenwald et al. 2024, [10.1038/s41586-024-07558-y](https://doi.org/10.1038/s41586-024-07558-y); Schlegel et al. 2024, [10.1038/s41586-024-07686-5](https://doi.org/10.1038/s41586-024-07686-5) [INFRA] | FlyWire and cross-connectome typing | CC BY-NC 4.0 (FlyWire data, v783) | Not our data; NC term | Cite |
| Zhang et al., arXiv:2404.17128 (v4 Aug 31 2024, unpublished) [B1] | Whole-brain LIF vs other neuron models; activation patterns depend on topology; 0.1 percent rewiring disrupts them | arXiv | No E/I stability protocol | Cite only |
| Aimon et al. 2019, *PLoS Biol* 17:e2006732, [10.1371/journal.pbio.2006732](https://doi.org/10.1371/journal.pbio.2006732) (PMC6395010, read) [B1] | Light-field near-whole-brain GCaMP6 at up to 100 Hz and ArcLight at 200 Hz; global activity rises during walking (R = 0.37 ± 0.19, n = 6); PCA/ICA regional components; data on CRCNS | CC BY; data CRCNS | Direct calibration target: our graph should be quiet at rest and regionally active during walking; ArcLight gives voltage, closer to spikes | Adopt (rest vs walk ratio, per-region components) |
| Mann, Gallen, Clandinin 2017, *Curr Biol* 27:2389, [10.1016/j.cub.2017.06.076](https://doi.org/10.1016/j.cub.2017.06.076) (PMC5967399) [B1] | Intrinsic functional network from whole-brain calcium; correlated regions at rest | PMC | Resting inter-region correlation matrix as a target | Adopt |
| Pacheco et al. 2021, *Nat Neurosci* 24:93, [10.1038/s41593-020-00743-y](https://doi.org/10.1038/s41593-020-00743-y) (Crossref-verified) [B1] | Auditory responses sparse and widespread; brain-wide ROI atlas | Publisher | Sparseness target for a sensory drive | Cite |
| Brezovec et al. 2024, *Curr Biol* 34:710, [10.1016/j.cub.2023.12.063](https://doi.org/10.1016/j.cub.2023.12.063) [B1] | Whole-brain locomotion maps; turning-related regions | Publisher | Region-level turning target for our gait loop | Adapt |

No published whole-brain *spiking* simulation of FlyWire or MaleCNS reports an
explicit E/I-balance or runaway-avoidance protocol; Shiu avoids the question
by silence at rest. Section 7 lists unreviewed repositories that do.

## 6. Embodiment and behavior benchmarks

| Item | Provides | Fit | Rec. |
| --- | --- | --- | --- |
| Álvarez-Salvado et al. 2018, *eLife* 7:e37815, [10.7554/eLife.37815](https://doi.org/10.7554/eLife.37815) (PMC6103744) [B1] | Walking odor tracking: upwind turn at onset, offset search; quantified turn rates and speeds; fitted phenomenological model | Direct target for our odor world plus body; no wind in our plume yet | Adopt |
| Demir et al. 2020, *eLife* 9:e57524, [10.7554/eLife.57524](https://doi.org/10.7554/eLife.57524) (PMC7609052); Kadakia et al. 2022, *Nature* 611:754, [10.1038/s41586-022-05423-4](https://doi.org/10.1038/s41586-022-05423-4) [B1] | Plume-encounter timing statistics; odor-motion sensing | Requires intermittent plume; later | Cite |
| Seelig et al. 2010, *Nat Methods* 7:535, [10.1038/nmeth.1468](https://doi.org/10.1038/nmeth.1468) (PMC2945246); Bahl et al. 2013, *Nat Neurosci* 16:730, [10.1038/nn.3386](https://doi.org/10.1038/nn.3386) [B1] | Walking optomotor turning on a ball; HS-cell correlates; object tracking without motion vision | Optomotor gain is a closed-loop target through our retina and gait adapter | Adopt (protocol) |
| Creamer 2018 (section 1) [B1] | Speed modulation by visual motion | Same | Adopt |
| Kain, Stokes, de Bivort 2012, *PNAS* 109:19834, [10.1073/pnas.1211988109](https://doi.org/10.1073/pnas.1211988109) (Crossref-verified); Gorostiza et al. 2016, *Open Biol* 6:160229, [10.1098/rsob.160229](https://doi.org/10.1098/rsob.160229) (PMC5204122) [B1] | Phototaxis Y-maze and T-maze protocols; individual variation; phototaxis depends on flight ability | Simple binary-choice target for vision; individuality is a persistence question | Adopt (Y-maze) |
| Seeds et al. 2014, *eLife* 3:e02951, [10.7554/eLife.02951](https://doi.org/10.7554/eLife.02951) (PMC4136539); Hampel et al. 2015, *eLife* 4:e08758, [10.7554/eLife.08758](https://doi.org/10.7554/eLife.08758) (PMC4599031) [B1] | Grooming sequence under dust; antennal grooming command neurons | Needs head/antenna joints (absent) | Cite only |
| Schulze et al. 2015, *eLife* 4:e06694, [10.7554/eLife.06694](https://doi.org/10.7554/eLife.06694) (PMC4468351) [B1] | Larval chemotaxis with ORN dynamics | Design reference for ORN filtering | Cite |
| Vaxenburg et al. 2025, *Nature*, [10.1038/s41586-025-09029-4](https://doi.org/10.1038/s41586-025-09029-4) (flybody) [B2][INFRA] | Whole-body MuJoCo fly with flight and walking tasks, RL policies | Apache-2.0 code; policies are hidden machinery for us | Adapt body/wing physics only |
| Wang-Chen and Ramdya 2026, *Curr Opin Neurobiol* 100:103244, [10.1016/j.conb.2026.103244](https://doi.org/10.1016/j.conb.2026.103244) [B1][B2] | Review of neuromechanical models and benchmarks | Orientation | Cite |

No standard fly-behavior benchmark suite with released scoring code was found
beyond FlyGym's task set (walking, terrain, vision-guided, odor taxis), whose
tasks are RL environments with engineered rewards.

## 7. Technology and projects, as of September 2026

Live-web survey; every link was opened. Dates are those shown on the pages;
anything not shown is marked unconfirmed.

| Project | What, date | Link | Gives us | License | Rec. |
| --- | --- | --- | --- | --- | --- |
| MaleCNS v1.0 [INFRA] | Janelia FlyEM male CNS, v0.9 Oct 3 2025, v1.0 Jun 8 2026; *Cell* paper Sep 3 2026 ("Sexual dimorphism in the complete Drosophila male central nervous system connectome"; Cell URL S0092-8674(26)00942-6; DOI not resolved by Crossref at survey time, unconfirmed) | [male-cns.janelia.org](https://www.janelia.org/project-team/flyem/male-cns-connectome) | Our graph; neuPrint, Clio, bulk tables | CC BY 4.0 | Adopted; pin v1.0 |
| BANC [INFRA][B1] | Female brain-and-nerve-cord connectome, ~188,000 neurons; Bates et al. preprint Aug 2 2025, *Nature* 656:957 2026, [10.1038/s41586-026-10735-w](https://doi.org/10.1038/s41586-026-10735-w) (PMC13518251) | [flywire blog](https://blog.flywire.ai/2025/11/03/the-banc-brain-and-nerve-cord/), [banc tools](https://github.com/jasper-tms/the-BANC-fly-connectome) | Second full CNS with sensory-to-motor loops through the cord; data license not stated on the tools page (unconfirmed) | Unconfirmed | Cite; compare DN/leg circuits |
| FlyWire v783 [INFRA] | Female brain; CC BY-NC 4.0 per [guidelines](https://home.flywire.ai/guidelines) | | Shiu's IDs | NC | Cite only (NC) |
| DOOMFLY (our pinned upstream) [INFRA][B1] | MaleCNS v1.0 LIF driving Doom; 166,700 neurons, 25.58 M edges; dopamine-gated rule on 4,184 synapses; "v6 candidate failed its visual, conditioning and survival validation gates"; 213 stars, 34 forks; commit dates not shown (unconfirmed) | [github.com/nftechie/doomfly](https://github.com/nftechie/doomfly) | Our kernel lineage | MIT | Keep pinned; no newer release seen |
| TheMrRaGe/flybrain [B1] | MaleCNS v1.0 LIF (162,517 neurons, 6.1 M connections) with steering, habituation, vision and olfactory conditioning "against the measured dopamine wiring"; 39 commits, dates unconfirmed | [github.com/TheMrRaGe/flybrain](https://github.com/TheMrRaGe/flybrain) | A parallel MaleCNS conditioning attempt; FINDINGS.md as comparator | Not stated (unconfirmed) | Read its findings; compare protocols |
| Eon Systems [B1][INFRA] | FlyWire LIF in NeuroMechFly v2, Mar 10 2026 article; taste-guided walking, grooming; authors state plasticity and learning "largely missing", hand-chosen brain-body mapping | [eon.systems](https://eon.systems/updates/embodied-brain-emulation), [fly-brain repo](https://github.com/eonsystemspbc/fly-brain) | Six-backend benchmark (Brian2, Brian2CUDA, PyTorch, NEST GPU, GeNN, Brian2GeNN) of the Shiu model; repo cites a "Nature 2026" paper, unconfirmed | GPL-2.0-or-later | Adapt (backend benchmark) |
| erojasoficial-byte and Ma-Dan/fly-brain [B1] | FlyWire v783 LIF (τ_m 10 ms) in NeuroMechFly, all-synapse Hebbian rule (η 1e-4, decay 1e-7); "individuality" preprint 2026, unreviewed | [Ma-Dan fork](https://github.com/Ma-Dan/fly-brain) | Example of hidden machinery risk (global Hebb, no controls) | MIT | Skip |
| Loihi 2 fly [INFRA] | Wang et al. arXiv:2508.16792, Aug 22 2025: FlyWire on 12 Loihi 2 chips | [arXiv](https://arxiv.org/abs/2508.16792) | Hardware path; no code seen | arXiv | Cite only |
| FlyGM [B2] | Jin et al. arXiv:2602.17997, Feb 20 2026 (v3 Jun 14 2026): connectome-shaped graph controller trained by RL for locomotion | [arXiv](https://arxiv.org/abs/2602.17997) | Uses wiring as architecture, not as physiology; a B2 comparator for "how much the adapter supplies" | CC BY 4.0 | Cite; B2 lead |
| State of Brain Emulation 2025 [INFRA][B3] | Zanichelli, Schons, Freeman, Shiu, Arkhipov, arXiv:2510.15745, Oct 17 2025 | [arXiv](https://arxiv.org/abs/2510.15745) | Field map and priorities | arXiv | Cite |
| FlyGym 2.x [INFRA][B1] | Full rewrite, March–April 2026; MjSpec backend; MuJoCo/Warp 3.9; GPU ~60× real time; FlyMimic muscle model (Özdil et al., arXiv:2509.06426, ICLR 2026) and flybody integrated; v2.0.1 Apr 16 2026, v2.1.0 latest; 1.x moved to `flygym-gymnasium` | [changelog](https://neuromechfly.org/changelog/), [repo](https://github.com/NeLy-EPFL/flygym) | Speed; muscle-level actuation; we run 2.1.0 already | Apache-2.0 | Adopt; verify our API pins |
| flyvis [B1] | v1.2.0 Aug 6 2025 | [releases](https://github.com/TuragaLab/flyvis/releases) | See section 1 | MIT | Adapt |
| Chen and Xi, bioRxiv 10.64898/2025.12.14.694122, Dec 16 2025 [B1] | FlyWire v783 static-connectome analysis of escape suppressing feeding | [bioRxiv](https://www.biorxiv.org/content/10.64898/2025.12.14.694122v1) | Circuit hypothesis; no dynamics | CC BY | Cite |
| Simulators [INFRA] | Brian2 (our lineage via Shiu), Brian2GeNN/GeNN, NEST GPU, PyTorch/JAX custom kernels; Eon's repo is the only side-by-side fly benchmark found | | Our exact-parity kernel is custom; a GeNN port is the cheapest speedup with an exactness test | Various OSS | Lead |

Not found as of September 2026: a peer-reviewed learning demonstration on a
whole-brain connectome-derived model with frozen, unpaired and reset controls.
The DOOMFLY, TheMrRaGe and Eon records all state that learning is not
demonstrated; the Rojas Aliaga preprint claims plasticity effects without such
controls.

### Section 7 ranked short list

1. FlyGym 2.1.0 GPU/Warp path and MjSpec API [INFRA]: confirm our pins, then use GPU batching for the readout-variance repeats.
2. Eon `fly-brain` backend benchmark [INFRA]: reuse its Brian2-vs-GPU parity harness pattern for a GeNN port of our damped kernel.
3. TheMrRaGe/flybrain FINDINGS.md [B1]: read as an independent MaleCNS conditioning attempt; do not import code.
4. BANC [B1]: cord-level sensory-motor loops for body-afferent validation.
5. FlyGM [B2 lead]: baseline for measuring adapter contribution.

## Ranked short lists by branch

**B1 biomimetic controller (adopt now)**

1. Handler 2019 timing rule: replace "every teacher spike depresses" with order-dependent sign (KC-before-DAN depress; DAN-before-KC potentiate; window under about 1 s, zero at 6 s; forward ISI 500 ms). Take the ISI values from Fig. 2/4 (graphical) and the 6 s null from the text.
2. Cohn 2015 magnitude rule: DAN-alone potentiation vs paired depression with 500 ms pairing; use as the second test of the same rule.
3. Riemensperger 2005 and Mao 2009: keep endogenous PPL1 odor responses; report the model's PPL101 odor spikes against these as qualitative targets (no spike rates published; unresolved).
4. Shiu 2024 sugar protocol: 10–200 Hz Poisson on annotation-selected sugar GRNs, 30 × 1,000 ms; compare MN9 recruitment on MaleCNS to their 100 percent.
5. Juusola and Hardie 2001: adapting photoreceptor impulse response and gain-vs-background to replace the `30 L/(0.02+L)` drive.
6. Zhao 2025 facet rays (already fetched) with a declared head registration.
7. Aimon 2019 and Mann 2017: rest-vs-walk global activity and resting region correlations as whole-brain calibration targets.
8. Pratt 2026 limit detectors: joint-limit thresholds for the unmapped leg proprioceptor subclass.
9. Álvarez-Salvado 2018 and Seelig 2010: odor-tracking and optomotor protocols as first closed-loop behavior targets.
10. Pospisil 2024 effectome eigenmodes on the signed MaleCNS matrix as a linear runaway diagnostic.

**B2 transfer to tools (all leads, none to adopt now)**

1. FlyGM (arXiv:2602.17997): a connectome-as-architecture RL controller; the comparator for "competence minus adapter".
2. Braun 2024 DN population statistics: an adapter-independent motor readout for transfer tests.
3. flybody (Vaxenburg 2025): alternative body with flight; policies excluded.
4. Wang-Chen and Ramdya 2026 review: benchmark framing.

**B3 alien scientist (all leads)**

1. Bennett 2021 prediction-error MB model: a minimal hypothesis-and-error loop in fly circuitry; test whether our graph's MBON→DAN edges produce it.
2. State of Brain Emulation 2025: falsification criteria for emulation claims.
3. Gkanias 2022 protocol battery (12 conditioning paradigms): a known-outcome surrogate task set.

**INFRA (adopt now)**

1. FlyGym 2.1.0 GPU path with our exact-parity test.
2. GeNN/Brian2GeNN port of the damped kernel, benchmarked as in Eon's repo.
3. MaleCNS v1.0 pin with the Sep 3 2026 *Cell* citation once its DOI resolves.
4. Lin 2024 network statistics recomputed on MaleCNS for E/I and rich-club checks.
5. License ledger: MaleCNS CC BY, FlyWire CC BY-NC (cite only), flyvis MIT, FlyGym Apache-2.0, eyemap repo GPL-3.0.

## Unresolved

Cell 2026 MaleCNS DOI; MaleCNS gustatory cell counts and modality labels;
published PPL1 odor spike rates; BANC data license; DOOMFLY and TheMrRaGe
commit dates; Eon's "Nature 2026" citation; OpenReview "online fitting
connectome-constrained Drosophila whole-brain" (login-gated, not read).
