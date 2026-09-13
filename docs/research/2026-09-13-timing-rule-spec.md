# Declared plasticity rule 2: the measured KC-to-MBON timing kernel

September 13, 2026. Written before any evaluation run. Replaces, for the next
attempt only, the candidate rule of `flybrain/conditioning.py` (kept unchanged
as the comparator).

## Source

Handler, Barnea, Ruta et al. 2019, Cell 178:60-75,
doi:10.1016/j.cell.2019.05.040 (PubMed Central full text read; Figure 2 image
inspected). Brain explant, gamma-4 compartment: Kenyon cells stimulated by a
500 ms acetylcholine iontophoresis, PAM dopamine neurons by five 100 ms
pulses (about 600 ms), one pairing, gamma-4 MBON GCaMP response before and
after. Inter-stimulus interval is defined as DAN onset minus KC onset.

Figure 2E, change in gamma-4 MBON response versus ISI (graphical estimates,
in the figure's dF/F units, mean of 5 to 6 flies each):

| ISI (s) | -6 | -1.2 | -0.6 | 0 | +0.5 | +6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| change | +0.15 | +1.55 | +0.05 | -0.85 | -0.65 | -0.10 |

Text: potentiation when DAN precedes KC, depression when DAN is concurrent
with or follows KC, minimal plasticity at 6 s. Figure 2D: at ISI 0 the post
response is roughly half the pre response (graphical). The same paper shows
DAN activation alone or odor alone does not produce the behavioral change;
Cohn et al. 2015 report that DAN activation alone potentiates KC-MBON
signaling on longer time scales; that term is not included here and is
recorded as a known omission.

## Declared rule

For every eligible edge from Kenyon cell k to the MBON, and every pair of
observed spikes (KC spike at t_k, teacher spike at t_d) with |t_d - t_k| at
most 6 s, the weight is multiplied by exp(eta * K(t_d - t_k)), where K is the
piecewise-linear interpolation of the table above normalized so that
K(0) = -1 (so K(-1.2 s) = +1.82, K(+0.5 s) = -0.76, K(+/-6 s) about -0.1
and +0.2, and K = 0 outside +/-6 s). Weight fractions are clipped to
[0.1, 2.0]; the ceiling is a chosen bound, not a measurement.

eta is set so that one pairing of the paper's kind gives the observed
halving at ISI 0. The paper's stimulation evokes an unknown number of
spikes; the declared assumption is 10 KC spikes and 30 teacher spikes per
pairing (300 pairs), so eta = ln(2)/300 = 0.0023 per pair. This is an
order-of-magnitude anchor and is recorded as such.

Compartment transfer: the measurement is in gamma-4 with PAM input; our
eligible synapse is gamma-1-pedc with PPL1 input. The direction of the
timing dependence is assumed to carry over (Hige et al. 2015 show
odor-specific depression in gamma-1-pedc with PPL1 pairing); the exact ISI
values may not. Declared.

The rule receives only observed spike counts per 5 ms bin for the eligible
presynaptic cells and the teacher. It gets no cue identity, no reward, no
action. Endogenous teacher spikes count exactly like driven ones, as
measured DAN odor responses are physiological.

## Readout with a variance estimate

Each cue test is repeated at five declared odor-onset phases (0, 20, 40, 60
and 80 ms added to the 500 ms onset) on fresh brains; the MBON response is
reported as mean and standard deviation over the five, before and after
training. A change counts only if it exceeds twice the baseline standard
deviation and has the sign the rule predicts for the arm.

## Evaluation

Same arms as the first odor conditioning run (forward, frozen, backward,
unpaired, no teacher current) on the declared calibrated brain with odor
cues. Predictions before the run: forward depresses A only; backward
potentiates A; unpaired and no-teacher-current change A by less than the
noise band; B unchanged in every arm within noise.
