# Declared interface: measured photoreceptor transduction for the retained R1-R6 inputs

September 13, 2026. Written before any code in `flybrain/photoreceptor.py`
ran. This declares how a per-receptor luminance time course, sampled once per
5 ms bin by the existing landmark rays, becomes a graded R1-R6 depolarization
and then a current on the retained MaleCNS R1-R6 nodes. It is the visual
counterpart of the [olfactory door](2026-09-13-odor-world-spec.md): luminance
in, a current vector out, nothing else. No learning rule, decoder, reward,
action or body takes part. The only full-graph runs scheduled by this document
are the short retina-only comparisons in section 7. Every DOI below was
verified through PubMed or Crossref before it was written here; figure values
are marked graphical and were read from the PMC figure images in this session.

## 1. What is being replaced

The pinned source encoder (`.runtime/brain/source/doom/engine.py`, `step`)
applies three declared, unmeasured choices: a discrete 10 ms low-pass of the
luminance updated once per frame, a retinal drive `30 L / (0.02 + L)`, and a
12-unit tonic current on L1/L2/L3/L5. The source itself labels the first two as
"NOT a calibrated phototransduction or light-adaptation model" and the third as
a workaround for graded lamina cells in a spiking proxy. The
[tonic-input finding](../findings/2026-09-13-tonic-input.md) showed that the
downstream response depends on the lamina current, and the
[visual-dynamics review](2026-09-13-visual-dynamics-evidence.md) named
Juusola and Hardie 2001 as the direct replacement for the first two choices.
This document replaces the first two with measured constants and leaves the
third in place as unresolved (section 5).

## 2. Sources retrieved and what was read

| Source | Verified identity | What was read | Use here |
| --- | --- | --- | --- |
| Juusola and Hardie 2001, *J Gen Physiol* 117(1):3-25, [10.1085/jgp.117.1.3](https://doi.org/10.1085/jgp.117.1.3), PMID 11134228, PMC2232468 | PubMed metadata; PMC full text; Figures 3, 4, 6 and 7 images inspected | In vivo intracellular R1-R6 recordings at 25 C, red-eyed wild type, five adapting backgrounds BG-4 to BG0 in about 1-log-unit steps (about 300 to about 3e6 effective photons/s), Gaussian contrast modulation (SD 0.35) and linear signal analysis | Every photoreceptor constant below |
| Juusola and Hardie 2001, *J Gen Physiol* 117(1):27-42, [10.1085/jgp.117.1.27](https://doi.org/10.1085/jgp.117.1.27), PMID 11134229, PMC2232470 | PubMed metadata and abstract | Temperature dependence 15 to 30 C; Q10 of information capacity 6.5 | Cited only: this module is fixed at the 25 C values of part I; no temperature term |
| Zheng et al. 2006, *J Gen Physiol* 127(5):495-510, [10.1085/jgp.200509470](https://doi.org/10.1085/jgp.200509470), PMID 16636201, PMC2151524 | PubMed metadata; PMC full text; Figure 2 image inspected | In vivo Drosophila R1-R6 and large monopolar cell (LMC) responses to 10 ms pulses (18.5, 6,000 and 18,500 photons) and naturalistic stimuli; LMCs respond with graded, phasic hyperpolarizations up to 45 mV, peaking before the photoreceptor voltage; time-to-peak versus intensity (Fig. 2H); response amplitude versus intensity (Fig. 2I) | The lamina transformation evidence, section 5; not converted to a current rule |
| Laughlin and Hardie 1978, *J Comp Physiol A* 128:319-340, [10.1007/BF00657606](https://doi.org/10.1007/BF00657606) | Crossref record only | Not retrieved (no open full text found in this session); its preparation is fly (*Calliphora*) and dragonfly, not *Drosophila* | Cited as the classic LMC light-adaptation reference; no value taken from it |
| Lappalainen et al. 2024, *Nature* 634:1132-1140, [10.1038/s41586-024-07939-3](https://doi.org/10.1038/s41586-024-07939-3), PMID 39261740, PMC11525180 | PubMed metadata; PMC full text (Methods) | Input stage of the flyvis model: greyscale video "sampled to a regular hexagonal lattice of 721 columns" is added to the voltage of the eight photoreceptor cell types; "the dynamic range of the input lies between 0 and 1"; integration step 20 ms; no photoreceptor transduction filter or adaptation; per-cell-type time constants and resting potentials are free parameters fitted to the optic-flow task; network initialized after 500 ms of grey | Comparator only: it documents that a task-trained connectome model also uses an uncalibrated luminance-to-voltage input, so flyvis is not a source of measured transduction constants |
| flyvis repository, [github.com/TuragaLab/flyvis](https://github.com/TuragaLab/flyvis) | Repository page read | License MIT (code); checkpoint data terms not stated on the release page (from the [landscape survey](2026-09-13-landscape.md)) | Nothing imported |

The Juusola et al. 2017 *eLife* microsaccade paper and Wardill et al. 2012
were not retrieved for this module; the compound-eye note already records the
former as a moving-stimulus caveat, and neither is needed for a static
per-receptor temporal filter.

## 3. Photoreceptor model

Per mapped R1-R6 cell, three states: an adapting background estimate B, a
1 ms history of log contrast, and the current membrane depolarization V above
the dark resting potential.

**Luminance units.** The renderer supplies L in [0, 1]. Declared mapping:
L = 1 is the brightest adapting background BG0 (about 3e6 effective photons/s
in the source's estimate), and each factor of ten below it is one background
step, so log10(L) = log10(I/I0) of the source's abscissa. L below 1e-4 (BG-4,
about 300 photons/s) is treated as the dimmest measured background; the source
has no constants below it. This mapping is a declaration, not a radiometric
calibration of the renderer.

**Background.** B follows L through a first-order low-pass with time constant
tau_B. The source does not report an adaptation time constant directly. The
BG0 gain curve (Fig. 6A) falls from about 20 mV per unit contrast at 3 Hz to
about 8 mV at 0.5 Hz (graphical); a first-order high-pass with that
attenuation at 0.5 Hz has tau = 0.44 / (2 pi 0.5 Hz) = 140 ms. Declared
tau_B = 150 ms, graphical, from BG0 only; the dimmer backgrounds show flatter
low-frequency gain, so a single tau_B overstates adaptation speed there.

**Contrast.** c = ln((L + eps) / (B + eps)) with eps = 1e-4 (the BG-4
luminance). To first order this is the Weber contrast (L - B)/B that the
source modulated; the log form bounds the response to large steps, which the
source did not measure with contrast modulation.

**Linear impulse response.** The source fits the normalized impulse response
with a log-normal in time,

    k(t) = exp(-(ln(t / t_p))^2 / (2 sigma^2)),

with time-to-peak t_p and width factor sigma (their "log-normal function",
Fig. 7A). The kernel here is that shape normalized to unit area, multiplied by
the contrast gain G(B), so that the response to a sustained unit log-contrast
is G(B) mV before adaptation of B removes it. The amplitude scale of the
source's Fig. 6G impulse response (peak about 5.5 mV at BG0) depends on an
unstated discrete normalization, so the gain is anchored to the mid-band gain
of the frequency response (Fig. 6A) instead. Constants, all interpolated
linearly in log10(B + eps) between the five backgrounds and held constant
outside them:

| Background | log10(I/I0) | G, mV per unit contrast (Fig. 6A, graphical) | t_p, ms (Fig. 6H filled squares, graphical; text: about 40 to about 20 ms) | sigma (Fig. 7A, graphical at BG-4 and BG0; intermediate values interpolated) | Dead time, ms (Fig. 6D, graphical; text: about 25 to about 10 ms; recorded, not applied: the log-normal fit absorbs it) | Steady depolarization above dark rest, mV (Fig. 4E, graphical; legend: mean rises 28 mV from BG-4 to BG0) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BG-4 | -4 | 3 | 33 | 0.42 | 22 | 2 |
| BG-3 | -3 | 10 | 27 | 0.38 | 17 | 9 |
| BG-2 | -2 | 15 | 24 | 0.35 | 13 | 19 |
| BG-1 | -1 | 17 | 23 | 0.32 | 11 | 25 |
| BG0 | 0 | 18 | 21 | 0.29 | 10 | 30 |

Other text values used: dark-adapted saturating impulse responses reach about
75 mV (Results, Fig. 3A), so V is clipped to [0, 75] mV; the light-adapted
steady state saturates 25-40 mV above rest and at BG0 is 39 +/- 9 percent of
the maximum dark impulse response (n = 14), consistent with the 30 mV entry;
the 3 dB cut-off saturates near 25 Hz at BG0; membrane time constant about
20 ms in darkness and 1-3 ms light-adapted (not modelled separately: the
log-normal impulse response already includes the membrane).

**Integration.** The kernel is sampled at 1 ms over 150 ms (beyond the 100 ms
window of Fig. 6G, in which every response has returned to baseline) and
convolved with the 1 ms contrast history; luminance is constant within each
5 ms bin; the output per bin is the mean V over its five substeps. Kernel
parameters are re-evaluated once per bin from that cell's B.

## 4. Conversion to the proxy's current units

R1-R6 are graded, non-spiking cells; in the retained proxy they are uniform
LIF units, as the source declares ("a DECLARED coarse spiking approximation to
graded cells"). This module keeps that approximation and declares the scale:

    I = 30 x V / V_ss(BG0) = 1.0 current unit per mV, clipped at 0.

The scale keeps the source's asymptotic bright-field drive (30 units at L = 1)
equal to the measured BG0 steady state (30 mV), so the two drives agree in the
adapted bright state and differ in their transients, adaptation and dark-side
behaviour. Under the proxy's isolated-cell relation
(`flybrain.odor_world.rate_for_current`) 30 units is 133 Hz and the 75 mV
clip is about 240 Hz; those rates are consequences of the proxy, not
photoreceptor measurements. Depolarizations below zero cannot be represented
as a negative current on a cell whose rest is its reset, so the clip at 0
discards hyperpolarizing transients (OFF responses) at the retina; the graph's
own histaminergic sign inversion is expected to carry OFF information through
the lamina instead.

## 5. Lamina stage: unresolved, source bias retained

What the sources give: LMCs respond to photoreceptor depolarization with a
graded, phasic hyperpolarization through histamine-gated chloride channels,
peaking before the photoreceptor voltage; to a bright 10 ms pulse the LMC
time-to-peak is about 15-20 ms against about 30 ms for R1-R6 (Zheng 2006
Fig. 2H, graphical), amplitudes up to 45 mV (text), and resting potentials of
-40 to -70 mV in the lamina (text). What they do not give: a mapping from an
LMC hyperpolarization to a spike rate, because LMCs do not spike, nor a basal
current for a spiking proxy. The retained graph already carries the R1-R6 to
L1/L2/L3 histaminergic edges with negative sign, so injecting an externally
computed LMC transform would count the same synapse twice. The 12-unit lamina
bias therefore stays in both compared drives as the source's declared
workaround; a bias sweep is not part of this comparison. Removing it is a
separate hypothesis already characterized in the tonic-input finding.

## 6. What flyvis assumes at the input, for the record

flyvis feeds luminance in [0, 1] directly into photoreceptor voltage on a 721
column lattice at 20 ms steps, and lets the fitted per-type time constants
absorb all early-vision dynamics. It therefore validates nothing about R1-R6
transduction constants and cannot be used as a source for them. Its MIT code
license permits reading its stimulus definitions; none are copied here.

## 7. Comparison scheduled by this document

`scripts/compare_photoreceptor_drive.py` drives only the mapped retina, no
body. Three luminance patterns on the existing inferred rays
(`flybrain.landmark_vision.retinal_rays`): a whole-field step 0 to 1 for
1,000 ms; a whole-field 5 Hz square-wave flicker 0/1 for 1,000 ms; and a 60
degree bright bar sweeping azimuth from -90 to +90 degrees over 1,000 ms
(both an ON and an OFF edge move at 180 degrees per second). Each condition:
500 ms dark, 1,000 ms stimulus, 1,000 ms dark; 5 ms bins. Two drives, the
source encoder (10 ms low-pass, 30 L/(0.02 + L)) and this module, each with
lamina bias 12; two brains, the pinned source NativeBrain and the calibrated
damped brain built by `flybrain.brain_configuration.configure_brain` from
`benchmarks/olfactory-route-measured-slow.json`. Twelve fresh-state runs of
2.5 s. Reported per run: whole-graph spikes per bin by window, T4 and T5
spikes by subtype and window, lamina and retina spikes, retinal drive
statistics, and settling after offset (first post-offset time at which the
100 ms moving mean of whole-graph spikes returns to within 10 percent of the
mean over the last 200 ms of the pre-stimulus window; "not settled"
otherwise). No prediction of which drive is better is made; the measured
drive is expected to show a large onset transient followed by adaptation,
which the source drive cannot produce.
