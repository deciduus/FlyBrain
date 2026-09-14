# ORN→PN unitary synaptic scaling and ORN convergence per glomerulus

Research note, 2026-09-14. Read-only literature extraction. Citations verified
against PubMed metadata (PMID/PMC/DOI) and full text read where accessible.
Source: PubMed / PubMed Central.

---

## Question 1 — Kazama & Wilson 2008

**Citation (verified).**
- Title: *Homeostatic matching and nonlinear amplification at identified central synapses*
- Authors: Hokto Kazama, Rachel I. Wilson
- Year / journal: 2008, *Neuron* 58(3):401–413
- DOI: [10.1016/j.neuron.2008.02.030](https://doi.org/10.1016/j.neuron.2008.02.030) — **matches the DOI the project has been using; confirmed correct.**
- PMID: 18466750
- PMC (free full text): [PMC2429849](https://pmc.ncbi.nlm.nih.gov/articles/PMC2429849/)

**What was read.** PMC2429849 full text (Summary, Results, and figure text for
Figures 3, 4, 5, 7, 8 and Figure S7). The programmatic full-text field returned
empty, so the HTML full text was read via the PMC article page. Individual
per-glomerulus mean uEPSC values are plotted in Figure 3A / Figure 4A but are not
tabulated numerically in the text; those points are figure-only and are labelled
as such (unresolved for exact values) below.

### Important correction to the task premise

The project's working description ("unitary EPSP amplitude differs between
glomeruli and is inversely related to the number of ORN inputs, so total ORN drive
per PN is roughly conserved") does **not** match what this paper reports. What
Kazama & Wilson 2008 actually show:

- **Unitary EPSC (current) DIFFERS across glomeruli** (larger for DL5, DM4; smaller
  for DM6, VM2; p < 10⁻⁶, ANOVA).
- **Unitary EPSP (voltage) is ~constant across glomeruli** ("relatively constant";
  p > 0.43, ANOVA). This uniformity is the "homeostatic matching."
- uEPSC amplitude is correlated with **PN dendritic tuft volume** (Pearson r = 0.75,
  p < 10⁻⁴, n = 39), NOT directly regressed against ORN number. Larger dendrites →
  larger uEPSC. Larger dendrites have lower input resistance, so a larger current
  produces the same voltage — hence uniform uEPSP.
- The difference in uEPSC is carried by the **number of release sites N**, not by
  quantal size or release probability (see Figure 7).

So the quantity conserved is the *postsynaptic depolarization per unitary input
(uEPSP)*, held uniform by matching current to dendrite size, not "total ORN drive"
via an inverse EPSP–ORN-count law. There is **no fitted equation or slope** relating
unitary strength to ORN number in this paper.

### Measured values (glomerulus-resolved where reported)

Glomeruli studied: **DM6, VM2, DL5, DM4.**

| Quantity | Value | n | Location |
|---|---|---|---|
| Mean uEPSC (all PNs pooled) | 29.0 ± 2.6 pA | 45 | Results text |
| Mean uEPSP (all PNs pooled) | 6.19 ± 0.45 mV | 23 | Results text |
| uEPSC group difference | DL5, DM4 > DM6, VM2 (p < 10⁻⁶, ANOVA) | — | Fig 3A / 4A |
| uEPSP across glomeruli | not significantly different (p > 0.43, ANOVA) | — | Fig 4B |
| uEPSC vs PN dendritic (glomerular) tuft volume | Pearson r = 0.75, p < 10⁻⁴ | 39 | Fig 3 / Fig S7 |

Per-glomerulus mean uEPSC and uEPSP values: **plotted in Fig 3A/4A/4B but not
given numerically in text — unresolved for exact per-glomerulus numbers** (would
require digitizing the figure; not done here).

### Quantal / release parameters

Multiple-probability fluctuation analysis (feasible only for the large-uEPSC
glomeruli **DL5 and DM4**; DM6/VM2 uEPSCs too small), Figure 5C:

| Parameter | Value |
|---|---|
| Quantal size q | 1.05 ± 0.11 pA |
| Release probability p | 0.79 ± 0.02 |
| Number of release sites N | 51.4 ± 7.8 |

Single-probability decomposition across all four glomeruli (Figure 7, n = 7, 4, 6,
5 for DM6, VM2, DL5, DM4):
- mEPSC (quantal) amplitude: no significant difference across glomeruli (p > 0.07).
- Release probability p: uniform across glomeruli (p > 0.36, ANOVA).
- Number of release sites N: significantly larger in the large glomeruli
  (DL5, DM4) than the small ones (p < 0.01, ANOVA). **N is the parameter that scales
  the uEPSC across glomeruli.**

**Paired-pulse ratio:** not reported as such. Short-term **depression** to strong /
repetitive stimulation is reported qualitatively (Figure 8; n = 6 cells) but not
distilled to a single PPR number in the text read.

**Kir2.1 manipulation:** lowering PN input resistance (Kir2.1) significantly
*increased* uEPSC amplitude (p < 0.005, t-test; n = 26 and 7), supporting the
current-to-dendrite matching interpretation.

### Firing rates

- **ORN spontaneous rate:** DM4 ORNs fire at "about 7 spikes/s" spontaneously
  (text; cited as unpublished/observation). No per-glomerulus table of ORN
  spontaneous rates is given here.
- **PN spontaneous firing rate per glomerulus:** not tabulated in this paper —
  unresolved from this source.

### ORN convergence numbers in this paper

Kazama & Wilson do **not** provide their own per-glomerulus ORN counts. They state
each PN receives input from "several dozen" ORNs, and report a linear correlation
between glomerular volume and the number of presynaptic ORNs (Figure S7), citing
ORN data to **de Bruyne et al. 1999; de Bruyne et al. 2001; Shanbhag et al. 1999.**
Exact per-glomerulus counts are not listed. This is why Question 2 needs a separate
anatomical source.

---

## Question 2 — ORNs (OSNs) per glomerulus, anatomical source

### Primary requested source: Grabe et al. 2016 — verified, but table access-limited

**Citation (verified).**
- Title: *Elucidating the Neuronal Architecture of Olfactory Glomeruli in the Drosophila Antennal Lobe*
- Authors: Veit Grabe, Amelie Baschwitz, Hany K. M. Dweck, Sofia Lavista-Llanos, Bill S. Hansson, Silke Sachse
- Year / journal: 2016, *Cell Reports* 16(12):3401–3413
- DOI: [10.1016/j.celrep.2016.08.063](https://doi.org/10.1016/j.celrep.2016.08.063) — verified
- PMID: 27653699
- PMC: none (Europe PMC reports inPMC = "N", not open access)

**Access status.** This specific Cell Reports article is not in PMC and is not
open access. Direct retrieval failed in this session: cell.com and ScienceDirect
returned HTTP 403; the PMC-style mirror returned a reCAPTCHA page. The paper's own
per-glomerulus OSN count table (the quantitative OSN-innervation map, and the
OSN-number vs glomerular-volume relation, from confocal reporter-line counts) could
**not be read here**. Its existence and scope are confirmed from the verified
abstract ("quantitatively mapped all olfactory sensory neurons innervating each
glomerulus, including sexually dimorphic distributions") but the numeric per-glomerulus
values are **unresolved from this session** and require the full text / its
supplement. Note also a documented caveat (below): Grabe's counts came from
transgenic Gal4 reporters, which a 2025 re-analysis found can under-count some
glomeruli (e.g. ab3/DM2).

### Accessible per-glomerulus counts from a connectome/anatomical alternative

Source read in full (open access): *The unique synaptic circuitry of specialized
olfactory glomeruli in Drosophila melanogaster* (eLife).
- DOI: [10.7554/eLife.88824](https://doi.org/10.7554/eLife.88824)
- PMID: 41114722; PMC: [PMC12537010](https://pmc.ncbi.nlm.nih.gov/articles/PMC12537010/)
- These are EM/connectome-derived complete neuron counts for three glomeruli.

| Glomerulus | OSNs (ORNs) | uPNs | Multiglomerular neurons | Source |
|---|---|---|---|---|
| DA2 | 44 | 7 | 180 | eLife 88824, connectome reconstruction |
| DL5 | 46 | 1 | 221 | eLife 88824, connectome reconstruction |
| VA1v | 107 | 5 | 74 | eLife 88824, connectome reconstruction |

(The paper notes DA2 and DL5 have "similar numbers of OSNs, 44 and 46".)

### Modern compiled resource (verified, open access) for a full table

*An integrated anatomical, functional and evolutionary view of the Drosophila
olfactory system* (EMBO Reports, 2025).
- DOI: [10.1038/s44319-025-00476-8](https://doi.org/10.1038/s44319-025-00476-8)
- PMID: 40389758; PMC: [PMC12187929](https://pmc.ncbi.nlm.nih.gov/articles/PMC12187929/)
- The full per-glomerulus OSN-number table is provided as its supplementary
  "Dataset EV1" (not inline in the article body; not extracted here). This resource
  explicitly updates/corrects Grabe et al. 2016 counts, favoring HCR-FISH in-situ
  quantifications and FlyWire/hemibrain connectome counts over the older transgenic
  reporter estimates, and confirms the shallow OSN-number–vs–glomerular-volume
  correlation is driven by Or (not Ir) glomeruli. Recommended as the source for a
  complete, current per-glomerulus ORN count table (via Dataset EV1).

**Verdict for Q2:** A full per-glomerulus ORN count table was **not obtainable in
this session** — Grabe 2016 (the primary requested table) is paywalled/CAPTCHA-blocked,
and the EMBO 2025 table lives in a supplementary dataset file not read here. Verified
per-glomerulus counts obtained: DA2 = 44, DL5 = 46, VA1v = 107 (eLife 88824). For the
complete table, retrieve Grabe 2016 Cell Reports full text/supplement or EMBO Reports
2025 Dataset EV1.

---

## Closing: form a simulation can apply, and what is unmeasured

**Measured relation (Kazama & Wilson 2008).** The simulator should treat the
*unitary EPSP (voltage) as the conserved quantity*, held approximately uniform
across glomeruli:

> unitary EPSP ≈ 6.2 mV (measured mean 6.19 ± 0.45 mV, n = 23), roughly
> glomerulus-independent.

The *unitary EPSC (current)* is what varies, scaling with the PN's dendritic tuft
size (uEPSC ∝ dendritic/glomerular volume, Pearson r = 0.75), with a pooled mean of
29.0 ± 2.6 pA (n = 45). Mechanistically the uEPSC scales through the **number of
release sites N** (≈ 51 for the large glomeruli DL5/DM4), while quantal size
(q ≈ 1.05 pA) and release probability (p ≈ 0.79) are held constant across glomeruli.
Reference glomeruli for the strong end: DL5/DM4 (N = 51.4 ± 7.8, q = 1.05 pA,
p = 0.79); weak end: DM6/VM2 (smaller uEPSC, N not resolvable by MPFA). A single-input
event thus delivers ~6 mV of depolarization regardless of glomerulus; the current
required to do so is matched to dendrite size / input resistance (confirmed causally
by Kir2.1, which raised uEPSC when input resistance was lowered).

**What is unmeasured / unresolved (do not invent):**
- No fitted equation/slope of unitary strength vs *ORN number* exists in Kazama &
  Wilson; the regression they publish is uEPSC vs dendritic tuft volume, and the
  volume↔ORN-number link is only a correlation citing de Bruyne 1999/2001 and
  Shanbhag 1999.
- Per-glomerulus numeric uEPSC/uEPSP means are figure-only (Fig 3A/4A/4B), not
  tabulated — treat any single-glomerulus current value as a graphical estimate.
- No paired-pulse ratio number; short-term depression is qualitative here.
- Per-glomerulus PN spontaneous firing rates: not reported. ORN spontaneous rate
  is given only for DM4 (~7 spikes/s).
- A complete per-glomerulus ORN-count table was not retrieved: Grabe 2016 (primary)
  is paywalled and its supplement unread; use Grabe 2016 full text/supplement or
  EMBO Reports 2025 (DOI 10.1038/s44319-025-00476-8) Dataset EV1 to populate it.
  Verified individual counts available now: DA2 = 44, DL5 = 46, VA1v = 107
  (eLife 88824, connectome).
