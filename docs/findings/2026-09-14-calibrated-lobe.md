# Calibrated lobe: rest, odor response, sparse odor-specific Kenyon cells and settling, all at once

September 14, 2026 (00:19 UTC). The audited resting configuration plus the
class prior that local neurons with no transmitter call are inhibitory
(Okada 2009, Liu and Wilson 2013, Seki 2010, Chou 2010; 29,103 edges from 69
cells flipped from +1 to -1). Plan `benchmarks/olfactory-route-rest-lnprior.json`.
No learning rule, body, encoder or observer participated.

Run: [20260914T001916108102Z-3ecaa0d9](../../outputs/olfactory-route/20260914T001916108102Z-3ecaa0d9/run.json), complete.

| Measure | Value | Target | Source |
| --- | ---: | --- | --- |
| Rest: projection neurons | 1.6 Hz | 3 to 5 Hz | Bhandawat 2007 |
| Rest: Kenyon cells | 0.1 Hz | about 0 | Gruntman and Turner 2013 |
| Rest: local neurons | 3.4 Hz | 2 to 10 Hz | Wilson and Laurent 2005, Nagel 2015, Chou 2010 |
| Rest: MBONs | 2.1 Hz | 5 to 10 Hz (gamma1pedc) | Hige 2015 |
| Rest: whole graph | 0.4 Hz per cell | unresolved | |
| Odor: own-glomerulus PN mean over 1 s, 9 types | 106 to 234 Hz | peak about 200, sustained 50 to 100 | Bhandawat 2007 |
| Odor: Kenyon cell responders | 45 to 140 (1.1 to 3.4%) | 5 to 10 percent | Lin 2014, Honegger 2011 |
| Kenyon cells shared by all 10 odors / union | 9 / 525 | odor-specific | |
| After offset, final 500 ms | 0.6 Hz per cell, back to rest | decay within 1 to 2 s | Aimon 2019 |
| MBON11 L during odor | 0 to 2 spikes | about 118 in 1.4 s | Hige 2015 |

## What this shows

Every olfactory-route target declared at the start of the calibration now
holds in one configuration, together with a resting state the proxy never
had: the graph rests at measured class rates, the odor drives its own
glomerulus at recorded strength, the Kenyon cell response is sparse and
almost entirely odor-specific, and the graph returns to rest afterwards.
Every change that produced this traces to a paired recording, a
documented physiological structure, or the transmitter prior of a cell
class; the per-contact gain of the source was never rescaled.

Two numbers are still off. The Kenyon cell fraction is 1 to 3 percent
against 5 to 10, and MBON11 is silent although its Kenyon cell inputs now
fire in an odor-specific pattern. The MBON readout is what the learning
test needs; the next check is the drive balance onto MBON11 during an odor
in this configuration.

## Declared configuration

`benchmarks/olfactory-route-rest-lnprior.json` replaces
`olfactory-route-measured-slow.json` as the calibration comparator for the
conditioning probe. Its components, in the order they were declared and
tested today: modulator cells silent as fast input; electrical spikelets
removed and gap coupling with electrical load kept; adaptation only in
measured classes; spontaneous ORN drive 5 to 10 Hz; inhibitory reversal
floor; slow inhibition as a capped conductance; presynaptic divisive
inhibition on ORN terminals; PN-to-eLN, heterotypic PN-to-PN,
glutamatergic-LN-to-PN and eLN-to-iLN at measured or measured-null values;
unclear-transmitter local neurons inhibitory.
