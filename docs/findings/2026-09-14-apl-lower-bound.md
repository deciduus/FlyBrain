# APL lower bound: without APL feedback the mushroom body loses its rest and its code

September 14, 2026 (00:25 UTC). On the calibrated lobe, APL's fast spike-driven
output was set to zero as a declared lower bound, because APL is a
non-spiking, graded, locally inhibiting interneuron (Amin et al. 2020,
doi:10.7554/eLife.56954, verified) and a spike-kick model cannot represent
it. Plan `benchmarks/olfactory-route-rest-apl.json`, 5,845 edges zeroed. No
learning rule, body, encoder or observer participated.

Run: [20260914T002549697154Z-0a1d29a0](../../outputs/olfactory-route/20260914T002549697154Z-0a1d29a0/run.json), complete.

| Measure | With APL spiking (comparator) | APL output zero | Target |
| --- | ---: | ---: | --- |
| Rest: Kenyon cells | 0.1 Hz | 16.3 Hz | about 0 |
| Rest: MBONs | 2.1 Hz | 40.7 Hz | 5 to 10 |
| Rest: PN / LN | 1.6 / 3.4 Hz | 1.7 / 3.0 Hz | 3 to 5 / 2 to 10 |
| Odor: own-glomerulus PNs | 106 to 234 Hz | 107 to 236 Hz | 50 to 200 |
| Odor: Kenyon cell responders | 45 to 140 (1 to 3%) | 944 to 1,163 (23 to 29%) | 5 to 10% |
| Kenyon cells shared / union | 9 / 525 | 923 / 1,474 | odor-specific |
| MBON11 L / R during odor | 0 to 2 / 0 | 0 to 11 / 333 | about 118 |

## What this shows

The prediction's second branch is the outcome: without APL feedback the
Kenyon cells fire 16 Hz at rest, every odor recruits a quarter of them, and
those are the same cells for every odor. APL inhibition is what makes the
mushroom body silent at rest and sparse and specific under odor, exactly as
Lin et al. 2014 found by silencing it. The lower bound is rejected; APL's
inhibition must be modeled as what it is, a graded output proportional to
its depolarization, not zeroed and not spiked.

The antennal lobe is unaffected by APL in either run, as expected.

## Declared next step

A graded-output cell type in the kernel: no spike threshold; each tick the
cell's outgoing edges deliver weight times a release function of its
depolarization above rest. The release scale is the one number without a
direct measurement; it will be calibrated on two physiological targets that
are not learning outcomes, the Kenyon cell responder fraction of 5 to 10
percent (Lin 2014, Honegger 2011) and the MBON-gamma1pedc resting rate of
5 to 10 Hz (Hige 2015), and declared before use. The comparator remains
`benchmarks/olfactory-route-rest-lnprior.json`.
