# Hallem & Carlson 2006 spontaneous firing rates per odorant receptor

**Scope.** Verbatim extraction of the per-receptor spontaneous firing rate row of
Table S1 (Supplemental Data) of Hallem & Carlson 2006, measured in the
`Delta ab3A` empty-neuron system with each Or expressed singly. Values are
reported by the paper to the nearest spike/s. Nothing here is modelled or
inferred; blanks mean the source did not state the value.

## Verified citation

Hallem, E.A., and Carlson, J.R. (2006). Coding of odors by a receptor
repertoire. Cell 125(1), 143-160. DOI
[10.1016/j.cell.2006.01.050](https://doi.org/10.1016/j.cell.2006.01.050).
PMID 16615896. Elsevier PII S0092-8674(06)00363-1.

Verification: the DOI was resolved via Crossref (title, authors, Cell 125:
143-160, April 2006) and, according to PubMed, record 16615896 carries the same
DOI, authors, and pagination. The first page of the supplied PDF prints the same
title, authors (Elissa A. Hallem and John R. Carlson, Yale), and
`DOI 10.1016/j.cell.2006.01.050`.

## What was read

- Supplied archive `Cell Press_20260913 (1).zip` contains the main article as
  `Coding-of-Odors-by-a-Receptor-Repertoire_cell.pdf` (18 pages, journal pages
  143-160). The other archive (`Cell Press_20260913.zip`) holds unrelated
  Neuron articles. Neither archive contains the Supplemental Data.
- The Supplemental Data PDF (14 pages) was fetched from the publisher's
  supplement CDN using the article PII
  (`https://ars.els-cdn.com/content/image/1-s2.0-S0092867406003631-mmc1.pdf`),
  the same file the main article points to at
  `http://www.cell.com/cgi/content/full/125/1/143/DC1/` (main PDF page 17,
  journal p. 159, "Supplemental Data").
- Table S1 is supplement page 4 (heading "Hallem and Carlson, Table S1"): a
  110-odorant x 24-receptor matrix of mean responses (spikes/s) with a final
  row labelled `spontaneous firing rate`. Table S2 is supplement page 5
  (concentration series and fruit odors) and has no spontaneous row.
- The row was read twice: visually from a 170-dpi render of page 4, and by
  coordinate-based word extraction (pdfplumber) aligning each number's x
  position with the column header row (`2a ... 98a`). Both reads agree.
- Consistency check against the main text: Figure 1 legend (main PDF page 3,
  journal p. 145) states inhibition was not quantified for receptors with
  spontaneous rates below 5 spikes/s, naming Or9a, Or22a, Or43b, Or47a, and
  Or59b. Table S1 gives exactly those five receptors values below 5 (3, 4, 2,
  1, 2) and no others.

## Table 1. Spontaneous firing rate per receptor (Hallem & Carlson 2006, Table S1)

Receptor names are given as `OrNN` following the column headers `2a ... 98a`.
The glomerulus column is filled only where the main article names a glomerulus
for that receptor in text (Figure 8 legend, main PDF page 15, journal p. 157).
Hallem & Carlson present the receptor-to-glomerulus map only graphically
(Figure 8), citing Couto et al. 2005 and Fishilevich & Vosshall 2005 for it, so
the remaining glomeruli are intentionally left blank here.

| Receptor | Spontaneous rate (spikes/s) | Glomerulus named by Hallem & Carlson 2006 |
| --- | --- | --- |
| Or2a | 8 | (not conclusively mapped or coordinates unavailable; excluded from Fig. 8) |
| Or7a | 17 | |
| Or9a | 3 | |
| Or10a | 14 | |
| Or19a | 29 | |
| Or22a | 4 | |
| Or23a | 9 | |
| Or33b | 25 | coexpressed in DM3 and DM5 (with Or47a and Or85a respectively) |
| Or35a | 17 | |
| Or43a | 21 | |
| Or43b | 2 | |
| Or47a | 1 | DM3 |
| Or47b | 47 | |
| Or49b | 8 | |
| Or59b | 2 | |
| Or65a | 18 | |
| Or67a | 11 | |
| Or67c | 6 | (not conclusively mapped or coordinates unavailable; excluded from Fig. 8) |
| Or82a | 16 | |
| Or85a | 14 | DM5 |
| Or85b | 13 | (not conclusively mapped or coordinates unavailable; excluded from Fig. 8) |
| Or85f | 7 | |
| Or88a | 26 | |
| Or98a | 12 | |

24 receptors extracted. Notes from the source: the paper tested 24 of the
antennal receptors (main PDF page 3); Or33b is described as "virtually
unresponsive" and coexpressed with Or47a (DM3) and Or85a (DM5); Or2a, Or67c,
and Or85b were left out of the glomerular analysis "either because the receptor
has not been conclusively mapped to a glomerulus or because the corresponding
glomerular coordinates were not available" (Figure 8 legend, journal p. 157).
Table S1 values are diluent-subtracted odor responses; the spontaneous row is
the background rate itself.

## Table 2. Or-to-glomerulus map from Couto et al. 2005 / Fishilevich & Vosshall 2005

**Unresolved.** Both sources were identified and their citations verified, but
neither full text could be read in this session, so no mapping table is
recorded:

- Couto, A., Alenius, M., and Dickson, B.J. (2005). Molecular, anatomical, and
  functional organization of the Drosophila olfactory system. Curr. Biol.
  15(17), 1535-1547. DOI
  [10.1016/j.cub.2005.07.034](https://doi.org/10.1016/j.cub.2005.07.034),
  PMID 16139208 (according to PubMed). Its Supplemental Data
  (`1-s2.0-S096098220500789X-mmc1.pdf`, 3 pages, Table S1 "Or Reporters") was
  retrieved and read; it lists reporter constructs and primers only and has no
  glomerulus column.
- Fishilevich, E., and Vosshall, L.B. (2005). Genetic and functional
  subdivision of the Drosophila antennal lobe. Curr. Biol. 15(17), 1548-1553.
  DOI [10.1016/j.cub.2005.07.066](https://doi.org/10.1016/j.cub.2005.07.066),
  PMID 16139209 (according to PubMed). No supplement file was found at the
  publisher CDN under its PII (S0960982205008936).
- Access attempts: cell.com and sciencedirect.com returned HTTP 403 to fetches;
  the cell.com article page loaded a bot-verification interstitial in the
  browser, which was not bypassed. Neither article is in PubMed Central.

To complete Table 2, open the Couto et al. 2005 main text (its Table 1 maps
each Or to sensillum and glomerulus) from an authenticated or interactive
browser session and transcribe it here with the page number.
