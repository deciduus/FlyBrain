# MBON drive: gain is not the lever; the projection neurons stop 200 ms into the odor

September 13, 2026. Follow-up to the
[modulator-zero finding](2026-09-13-modulator-zero.md). Measured target from
Hige et al. 2015 (doi:10.1016/j.neuron.2015.11.003, PMC full text): in vivo
whole-cell recording of MBON-gamma1pedc, 1 s odor at 2 percent, spikes
counted from 0 to 1.4 s after onset, 118 +/- 8 spikes for octanol and
110 +/- 11 for methylcyclohexanol before pairing (n = 7); pairing reduced the
CS+ response to 24 +/- 7. No learning rule, body, encoder or observer
participated in the runs below.

## Gain sweep (recorded under `outputs/mbon-gain/sweep.json`)

All 4,184 Kenyon-cell-to-MBON11 edges (both sides) scaled by 1, 2, 4, 8 and
16 on the modulator-zero configuration, odor A (ORN_DM5) and B (ORN_VA6):

| Gain | MBON11 L spikes, A / B | MBON11 R, A / B |
| ---: | --- | --- |
| 1 | 0 / 0 | 4 / 2 |
| 2 | 4 / 6 | 8 / 8 |
| 4 | 12 / 5 | 12 / 10 |
| 8 | 11 / 9 | 16 / 14 |
| 16 | 17 / 11 | 19 / 14 |

Sixteen times the anatomical weight yields 17 spikes against a measured 118.
The synapse strength cannot be the explanation; the sweep is recorded and
no gain is adopted.

## Time course (odor A, spikes per 100 ms from onset)

| Population | 0-100 | 100-200 | 200-300 | 300-400 | later |
| --- | ---: | ---: | ---: | ---: | ---: |
| all local neurons (420) | 3 | 3,653 | 188 | 126 | under 20 |
| cholinergic eLNs (137) | 0 | 843 | 0 | 0 | 0 |
| all projection neurons (686) | 7 cells | 465 cells | 9 cells | 8 cells | 0 to 5 cells |
| DM5 projection neurons (7) | 7 cells | 7 cells | 0 | 0 | 0 |
| Kenyon cells (4,064) | 0 | 479 spikes, 74 cells | 0 | 0 | 0 |
| APL | 0 | 27 | 0 | 0 | 0 |

The driven glomerulus's own projection neurons fire for 200 ms and then stay
silent for the remaining 800 ms of the odor while their ORNs continue at 40
to 68 Hz. The lobe-wide burst in the second 100 ms (3,653 local neuron
spikes, 465 projection neurons) builds slow inhibition and adaptation that
then hold every projection neuron off, including the one glomerulus that
should keep responding. Kenyon cells therefore fire only in that burst, and
no MBON can integrate for 1.4 s.

## Interpretation

The measured picture is different: Bhandawat and Wilson 2007
(doi:10.1038/nn1976) report projection neuron responses that rise and decay
faster than ORN responses but continue through a 500 ms odor; Hige's 118
spikes require sustained Kenyon cell drive. The proxy's residual defect is
the lobe-wide onset burst identified earlier, now seen from the other side:
its aftermath silences the responding glomerulus. The next measured checks
are the projection neuron time course (Bhandawat 2007 Figures 2 and 3,
values only in figures) and local neuron odor-evoked rates (Chou et al.
2010, doi:10.1038/nn.2489), to determine which stage overshoots at onset.
No parameter is changed by this finding.
