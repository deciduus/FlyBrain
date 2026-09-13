# Measured photoreceptor drive: a transient the source could not make, and still no T4/T5

September 13, 2026. `flybrain/photoreceptor.py` replaces the source encoder's
10 ms low-pass and `30 L/(0.02 + L)` with the adapting log-normal impulse
response, background-dependent gain and steady depolarization of Juusola and
Hardie 2001 (in vivo R1-R6, 25 C; constants and their figure provenance in
[the spec](../research/2026-09-13-photoreceptor-spec.md) and
`benchmarks/photoreceptor.json`). The conversion to the proxy is declared:
one current unit per millivolt, chosen so that the adapted bright field
(30 mV) equals the source's asymptotic 30 units. R1-R6 are graded in the fly
and spiking LIF proxies here; that approximation is inherited, not measured.
The lamina stage is unresolved and the source's 12-unit L1/L2/L3/L5 bias stays
in every condition. Retina only; no body, learning, decoder or action.

Run: [20260913T220038848Z-0030a7a6](../../outputs/photoreceptor-compare/20260913T220038848Z-0030a7a6/run.json),
complete, 102 s wall; twelve fresh-state runs of 2.5 s (500 ms dark, 1,000 ms
stimulus, 1,000 ms dark; 5 ms bins), three stimuli on the existing inferred
rays (whole-field step, 5 Hz whole-field flicker, 60 degree bar sweeping
-90 to +90 degrees), two drives, two brains (pinned source; calibrated
damped brain from `benchmarks/olfactory-route-measured-slow.json`).

## What changed at the retina

| Step 0 to 1, per mapped R1-R6 cell | Source encoder | Measured drive |
| --- | ---: | ---: |
| Drive 5, 15, 35, 55 ms after onset, units | 28.5, 29.4, 29.4, 29.4 | 20.3, 56.6, 66.0, 54.5 |
| Peak drive, time of peak | 29.4 units, 15 ms | 71.0 units (71 mV, below the 75 mV clip), 30 ms |
| Drive at 1,000 ms | 29.4 | 30.0 |
| Drive 5, 15, 25 ms after offset | 28.5, 26.1, 21.4 (10 ms decay) | 29.7, 1.9, 0.0 (clipped hyperpolarizing transient) |
| Dark drive | 0 | 2.0 units (BG-4 steady state, below the 7-unit threshold: no isolated spiking) |
| Retina spikes, peak bin, both brains | 3,335 (one per cell, 200 Hz) | 6,171 to 6,669 (two per cell, the 2.2 ms refractory limit) at 25 ms |
| Retina spikes per cell per second during the stimulus, source brain | 131 Hz | 145 Hz |

The prediction in the plan held: a transient near the clip within 50 ms,
adapting towards 30 units over a few hundred milliseconds; the source drive
is a monotone 10 ms rise. Two consequences that were not predicted: the log
contrast with the BG-4 floor holds the clipped voltage at zero for more than
a second after a bright field (the fly does dark-adapt slowly, but this
duration is a property of the declared floor, not a measurement), and the
transient drives every retinal proxy cell to its refractory ceiling, twice the
source's already saturated one spike per bin. Under 5 Hz flicker the measured
drive re-triggers a transient at each ON phase (retina 1,534 versus 233
spikes per bin ON versus OFF on the calibrated brain; source encoder 1,300
versus 266), so its ON/OFF modulation is somewhat deeper.

## What changed downstream

| Whole-graph spikes per 5 ms bin | Source brain, source encoder | Source brain, measured | Calibrated brain, source encoder | Calibrated brain, measured |
| --- | ---: | ---: | ---: | ---: |
| Dark pre-stimulus (bias only) | 1,354 | 1,354 | 863 | 863 |
| Step | 3,199 | 3,427 | 1,267 | 1,354 |
| Flicker | 2,515 | 2,446 | 1,082 | 1,192 |
| Moving bar | 1,728 | 1,829 | 661 | 754 |
| Post-offset late window (step) | 1,340 | 1,335 | 282 | 277 |
| T4a-d and T5a-d spikes, any window, any stimulus | 0 | 0 | 0 | 0 |
| Lamina L1/L2/L3/L5 spikes per bin, dark then step | 1,148 then 842 | 1,148 then 839 | 560 then 243 | 560 then 247 |

- The lamina behaves as the retained signs dictate: light reduces lamina
  spiking through the inhibitory R1-R6 edges (about 27 percent on the source
  brain, 56 percent on the calibrated brain), identically for both drives.
- Whole-graph activity during a stimulus differs by 3 to 14 percent between
  drives, in the direction of the extra retinal spikes; the moving bar
  lowers whole-graph activity below the dark baseline on the calibrated
  brain (661 to 754 versus 863) because light inhibits the lamina cells that
  the bias keeps active.
- On the source brain both drives return to the dark baseline within 30 ms
  (source encoder) or 5 ms (measured, whose drive collapses to zero at
  offset) of stimulus offset. On the calibrated brain the settling measure is
  undefined: its dark baseline is not stationary (863 per bin in the pre
  window, about 275 in the late post window) because universal adaptation
  and depression run down the bias-driven activity over the 2.5 s; the
  post-offset level is the same for both drives (282 versus 277).
- Every T4 and T5 subtype is silent in every window of every condition, as in
  the tonic-input finding. The measured transduction changes the retina and
  the retina alone; nothing named in the motion pathway responds to a step,
  a flicker or a moving bar through this graph with this proxy and this
  lamina bias.

## Interpretation

The photoreceptor stage is now measured where the source was declared, and
it behaves as the source data say a photoreceptor behaves: a large, fast
onset transient, adaptation to a 30 mV plateau within a few hundred
milliseconds, OFF hyperpolarization. None of that reaches T4/T5. The
remaining candidates are the ones the tonic-input finding already named, and
this experiment narrows them: the retinal input shape is not the reason for
the silence, because the two drives differ substantially at the retina and
not at all at T4/T5. What is left is the spiking-proxy representation of the
graded lamina and medulla cells (a 12-unit constant on four types; a
hyperpolarizing LMC has no representation in a cell whose rest is its reset),
the uniform LIF parameters of those cells, and the sign/weight mapping of the
lamina-to-medulla edges. A lamina rule cannot be sourced from Zheng 2006
alone, because LMCs do not spike and the graph already holds the
histaminergic synapse; the next measured step is therefore a graded (or
rate-coded) representation for L1/L2/L3 driven by the photoreceptor voltage
this module now produces, declared against the LMC time-to-peak and
amplitude data, and tested with the same three stimuli.

Two limits of this module to carry forward: the dark recovery time is set by
the declared luminance floor, and the 71-unit transient saturates the proxy's
refractory ceiling, so the transient's shape is not transmitted, only its
presence. Neither can be fixed by a constant from the same source.

## Constants and provenance

All from Juusola and Hardie 2001 (doi:10.1085/jgp.117.1.3), read from the
PMC text and figure images. Text values: 75 mV maximum dark impulse response;
BG0 steady state 39 +/- 9 percent of it; time-to-peak about 40 to about 20 ms;
dead time about 25 to about 10 ms; backgrounds about 300 to about 3e6
photons/s. Graphical estimates: contrast gain 3, 10, 15, 17, 18 mV (Fig. 6A);
time-to-peak 33, 27, 24, 23, 21 ms (Fig. 6H); log-normal width 0.42 to 0.29
(Fig. 7A, ends read, middle interpolated); steady depolarization 2, 9, 19,
25, 30 mV (Fig. 4E); background time constant 150 ms (Fig. 6A BG0
low-frequency roll-off). Declared, not measured: luminance 1.0 equals BG0;
log contrast with a 1e-4 floor; one current unit per millivolt; the 12-unit
lamina bias. flyvis (Lappalainen et al. 2024, MIT code) was read for its
input stage and contributes no constant: it adds luminance in [0, 1]
directly to photoreceptor voltage at 20 ms steps. Laughlin and Hardie 1978
was identified (doi:10.1007/BF00657606) but not retrieved.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe -m pytest tests/test_photoreceptor.py -q
.runtime/brain/venv/Scripts/python.exe scripts/compare_photoreceptor_drive.py
```
