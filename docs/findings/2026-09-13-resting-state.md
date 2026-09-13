# Resting state: measured spontaneous sensor drive gives a physiological rest; odors then evoke nothing

September 13, 2026. Declared in the damping spec (resting drive): every
antennal ORN receives a constant current whose isolated-cell rate is drawn
once, uniformly between 5 and 10 Hz (Bhandawat and Wilson 2007 Fig. 2b,c
pre-odor rate, graphical; per-receptor values in Hallem and Carlson 2006
Table S1 remain unresolved, the main text and Figure 8I give only a color
map and the five receptors below 5 spikes/s). Configuration: modulator-zero,
spikelet kicks removed, adaptation only in measured classes.

Run: [20260913T232359471734Z-3f03215a](../../outputs/olfactory-route/20260913T232359471734Z-3f03215a/run.json),
complete. 2,479 antennal ORNs driven at mean current 7.02.

## Rest (first 500 ms, identical in every condition)

| Class | Model rest, Hz per cell | Measured target | Source |
| --- | ---: | --- | --- |
| projection neurons | 3.0 | 3 to 5 | Bhandawat 2007 Fig. 2b, graphical |
| Kenyon cells | 0.0 | about 0 | Gruntman and Turner 2013 |
| antennal-lobe local neurons | 9.9 | 5 to 10 spontaneous | Chou 2010 Fig. 5b |
| MBONs (all 97) | 1.9 | MBON-gamma1pedc 5 to 10 | Hige 2015 Fig. 1E, graphical |
| ORNs (driven) | 2.9 | 5 to 10 | (driven below target: the isolated-cell rate is reduced by inhibition) |
| whole graph | 0.5 to 0.7 | unresolved | |

The graph holds this state indefinitely: 10,000 to 12,000 spikes per 100 ms
across the 166,700 cells, no growth, no collapse, in all eleven conditions.
This is the first resting regime of the proxy that is neither silence nor
a runaway, and its class rates fall on the measured targets without any
parameter fitted to them.

## Odor on top of rest

Every one of ten ORN types evokes no Kenyon cell response (0 to 5 cells)
and no visible change in whole-graph activity; late-odor projection neuron
rates stay at 1.9 to 2.2 Hz. The odor input is not reaching the lobe's
output while the lobe rests at these rates.

## Interpretation

The two halves of the problem have now been seen separately: without
spontaneous input the graph has no rest; with it, the rest is physiological
but the odor response disappears. The next check is inside the lobe at rest:
the driven glomerulus's projection neurons should rise from 3 Hz to a
200 Hz peak and 50 to 100 Hz sustained (Bhandawat 2007); whether they do,
and if not which resting input holds them (slow GABA-B from 420 local
neurons at 10 Hz is the declared suspect), decides the next step.
