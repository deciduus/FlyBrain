# Spikelet removal and class-specific adaptation: the lobe burst is gone; a slow whole-brain state appears

September 13, 2026. Two declared runs after the
[MBON drive finding](2026-09-13-mbon-drive.md). No learning rule, body, encoder
or observer participated.

## Run A: electrical spikelet kicks removed, gap coupling kept

[20260913T230129590308Z-01d6106c](../../outputs/olfactory-route/20260913T230129590308Z-01d6106c/run.json),
plan `benchmarks/olfactory-route-measured-gaponly.json`. Reason declared
before the run: a 1.5 ms, 50 mV spike through a coupling ratio of 0.012 into
a 20 ms membrane adds about 0.05 mV; the measured spike-triggered averages
(0.5 to 1.2 mV) begin before the spike and are the graded coupling already
modeled, so the added 0.6 and 0.8 mV kicks double-counted it. In the onset
cascade those kicks supplied 1.0 of 1.3 million positive drive units onto
non-driven projection neurons in 200 ms.

Result: the lobe-wide onset burst is gone for seven of ten types (whole-graph
100 to 600 spikes per 100 ms, sustained through the odor, settling after);
three types (DA4m, DL1, VA6) still build a slower lobe-wide state from
200 ms. Kenyon cell responders fall to 0 to 48 per odor (0 to 1.2 percent).
The driven glomerulus's projection neurons fire only 5 to 18 Hz through the
odor against a measured 200 Hz peak and 50 to 100 Hz sustained
(Bhandawat and Wilson 2007, doi:10.1038/nn1976, Figure 2b and 2c, graphical),
because the universal adaptation fitted to bursting eLNs (b 0.5, 1,400 ms)
caps every cell's sustained rate near (I - 7) / 0.7 Hz.

## Run B: adaptation only where an intrinsic measurement exists

[20260913T230730686991Z-e991a83d](../../outputs/olfactory-route/20260913T230730686991Z-e991a83d/run.json),
plan `benchmarks/olfactory-route-measured-classadapt.json`. eLNs keep b 0.5
(Huang 2010), other antennal-lobe local neurons b 0.15 (Chou et al. 2010,
doi:10.1038/nn.2489, Figure 5d: population 25 to 10 Hz over 500 ms,
graphical), every other cell b 0.

Result: every type, including the 14-cell ORN_VM6l, now drives a slow
whole-brain state that builds over 300 to 500 ms to about 10,000 spikes per
100 ms across 3,300 to 4,500 cells and does not settle. Kenyon cells stay
sparse (0 to 77) and odor-specific (no cell shared, 168 in the union) but
MBON11 is silent. The universal adaptation had been acting as a global brake
on circuits outside the lobe, where no measurement supports it, and without
it the rest of the graph sustains itself.

## Interpretation

Both defects are now separated and named. In the antennal lobe the measured
values give a settled, graded, odor-specific but too-weak response (Run A):
projection neurons under-fire because of an adaptation they should not
have, and Kenyon cells under-respond in turn. Outside the lobe the graph
carries a slow self-sustaining state whenever any activity reaches it
(Run B), which universal adaptation had hidden. The whole-brain state, not
the lobe, is the remaining calibration target, and the measured references
for it are whole-brain activity recordings (Aimon et al. 2019, Mann et al.
2017, in the landscape survey) rather than any single synapse. No parameter
is changed by this finding; the declared configuration for conditioning
remains `benchmarks/olfactory-route-measured-slow.json` with the
modulator-zero variant, and the readout deficit there is understood.
