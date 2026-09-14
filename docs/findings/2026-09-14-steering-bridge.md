# Connectome bridge blocker: smell lateralizes at the projection neurons but not at the descending steering neurons (2026-09-14)

The chemotaxis assay (`2026-09-14-chemotaxis-assay.md`) reads the antennal-lobe projection-neuron left-right difference and OUR code maps it to a turn. The next bridge step is to route the odor signal through the connectome's own pathway to the descending steering neurons and read the brain's real steering command instead. Probe: calibrated final-lobe brain, bilateral ORN drive (14 vs 4 to put the odor on one side), 1.5 s, measured lateral activity at three depths.

## Result (mean Hz, left vs right)

| drive | PN L / R (L-R) | descending L / R (L-R) | DNa02 L / R |
|---|---|---|---|
| rest | 3.9 / 7.6 (-3.7) | 2.80 / 3.06 (-0.26) | 0.0 / 1.3 |
| odor LEFT | 45.4 / 41.1 (+4.3) | 3.71 / 4.51 (-0.81) | 4.0 / 4.0 |
| odor RIGHT | 31.3 / 53.2 (-21.9) | 3.98 / 5.02 (-1.03) | 1.3 / 4.7 |

## Diagnosis

- **Projection neurons carry a strong, usable lateral odor signal.** Odor on the right shifts the PN left-right difference by ~26 Hz toward the right; odor on the left shifts it back. This is the brain's own spatial representation of odor side, and reading it (as the chemotaxis assay does) is reading a real connectome computation, not a hand-built signal.
- **Descending neurons do not.** The left-right difference across the 1,300 descending neurons is ~-0.3 to -1.0 Hz and does not cleanly track the odor side (both odors push it the same way). DNa02, the known steering descending neuron, has only 2 cells here and reads noisily (it tracks odor-right but not odor-left).
- So the connectome's own pathway from smell to a descending steering command is not usable yet. The lateral signal is present at the antennal lobe and lost through the intermediate pathway (lateral horn / mushroom-body output to premotor descending) which is uncalibrated.

## Consequence for the bridge

The honest current bridge reads the deepest layer that carries a clean signal: the projection neurons. That IS the brain deciding which side smells stronger; our decoder only maps its sign to a turn. Routing the decision the rest of the way to the descending motor command, so the brain issues its own steering, is blocked by the uncalibrated lateral-horn-to-descending pathway.

## Next

Trace the measured chemotaxis steering pathway (antennal lobe -> lateral horn -> descending; not the mushroom body, which is for learned odor value) and calibrate those specific hops, then re-probe whether the descending neurons carry a clean odor-side signal. Until then, the PN readout is the honest deepest bridge point.

## Pinpoint: the signal dies at the projection-neuron -> lateral-horn hop

Lateral steering swing (odor-left minus odor-right of the L-R activity difference) per layer:

| layer | n | swing (Hz) |
|---|---|---|
| projection neurons (ALPN) | 686 | +26.2 |
| lateral horn (LH-typed) | 2028 | +1.3 |
| MBON | 97 | +1.0 |
| descending | 1304 | +0.2 |
| central-brain intrinsic | 32080 | +0.9 |

The lateral odor signal collapses ~20-fold in the single PN -> lateral-horn hop and is flat thereafter. Two readings, to be distinguished next: (a) the PN -> lateral-horn weights are uncalibrated (source per-contact gain) and under-drive the lateral horn, so the signal is lost artefactually; or (b) the lateral horn genuinely integrates odor for identity/value and the bilateral steering comparison is an early computation that lives at the projection neurons. Under (b), reading the PN left-right difference is the biologically correct bridge point, not a shortcut. Deciding between (a) and (b) is the concrete next experiment: calibrate the PN -> lateral-horn hop against a measured lateral-horn odor response and re-probe the swing.

## The lateral horn fires but is uncalibrated (resolves toward interpretation a)

Wiring: the lateral horn is 95% ipsilateral (median 100% same-side projection-neuron input, 1876 of 2023 cells >80% ipsi), so laterality is anatomically preserved into the lateral horn -- interpretation (b), that the lateral horn blends the sides, is refuted. Function: the lateral horn does respond to odor (rest ~2 Hz, odor ~6-8 Hz) but the odor-side difference is drowned: under odor-left the right lateral horn still rose more than the left (resting right-bias plus uncalibrated background inputs dominate the ~26 Hz projection-neuron swing). So the collapse is a calibration issue (the whole antennal-lobe-to-descending pathway runs on the source's uncalibrated gains), not anatomy. The steering bridge is therefore reachable by extending the measured calibration downstream from the antennal lobe, the same way the lobe itself was fixed; until then the projection-neuron readout is the honest deepest bridge point.
