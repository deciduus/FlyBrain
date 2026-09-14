# Declared mechanism: universal activity-dependent damping

September 13, 2026. Written before any evaluation run. This is the declared
physiological hypothesis required by backlog row 1 after the
[olfactory calibration finding](../findings/2026-09-13-olfactory-calibration.md)
ruled out uniform weight scaling and the source's sign option.

## Why this and not a circuit edit

The user's constraint is minimal human choice and biological grounding. The
retained proxy already applies one rule to every neuron and every synapse. The
mechanism added here keeps that property: the same equations, with the same
published constants, act on every synapse and every cell. No cell type,
region or circuit is singled out. The alternative, editing excitatory local
neuron output by hand, is deferred and recorded as such.

## Stage 1: short-term synaptic depression on every synapse

Source: Nagel and Wilson 2014, Nature Neuroscience, doi:10.1038/nn.3895
(retrieved from PubMed Central). They fitted a standard depression model to
recorded Drosophila ORN-to-PN excitatory postsynaptic currents: after each
presynaptic spike the available synaptic resource is multiplied by a factor,
and it recovers toward 1 with a time constant. For the fast, nicotinic
(IMI-resistant) component the fitted values were factor 0.77 and recovery
1006 ms. The retained proxy's 5 ms synapse is a fast component, so those two
numbers are used unchanged.

Model, per presynaptic neuron i with resource x_i in (0, 1], initial 1:

- between spikes: dx_i/dt = (1 - x_i) / 1006 ms
- when a spike of i is delivered (1.8 ms after it fires): every outgoing
  edge adds weight * x_i to the target's synaptic variable, then x_i *= 0.77

The resource is one number per presynaptic cell, so all of a cell's outgoing
synapses depress together. This is the same simplification the source model
makes for weights (one gain per synapse count). Applying the resource at
delivery rather than at spike time shifts recovery by 1.8 ms; declared.

The two constants are the only parameters. They are taken from the paper's
fit, not tuned. They were measured at one synapse type; applying them
everywhere is the universality hypothesis under test, not a measurement.

## Stage 2, only if stage 1 fails calibration: spike-frequency adaptation

Every neuron gets an adaptation current a_i: it increases by b at each spike
and decays with time constant tau_a, subtracting from the membrane drive. This
stage is not run unless stage 1 fails. Its constants must be sourced from a
Drosophila measurement before it runs; no Drosophila value has been retrieved
yet. The kernel implements the term so that stage 2 needs no further code
change, and with b = 0 the term is inert.

## Exactness requirement

With factor 1 and b = 0 the new kernel must reproduce the pinned kernel's
spike counts and state arrays exactly on the full graph. That parity is a
test, run before any calibration.

## Calibration protocol and targets

The olfactory-route probe, unchanged, on the same eleven rule-selected ORN
types, with the damped model at the source weight and source signs:

1. No sustained activity: zero whole-graph spikes 1,000 ms after odor offset.
2. Kenyon cell responders during the odor between 5 and 10 percent of 4,064
   (Lin et al. 2014; Honegger et al. 2011).
3. Responder sets differ between odors: the set shared by all eleven odors is
   small relative to each odor's set.

A fourth, informational readout: MBON11 and PPL101 spikes during the odor.
No conditioning experiment, cue partition or learning outcome takes part in
this calibration. If stage 1 meets all three targets, it becomes the declared
brain configuration for the next conditioning attempt; if it fails, stage 2
is sourced and declared before it runs.

## Addendum, September 13, 2026: measured pathway correction

Written before its evaluation run. Stage 1 met the settling target and failed
the sparseness targets ([finding](../findings/2026-09-13-damping-stage1.md)).
The [ignition-origin finding](../findings/2026-09-13-ignition-origin.md) showed
the source's per-contact gain is right at the measured ORN-to-PN synapse
(proxy 0.30 versus measured 0.31 of threshold) and that the burst spreads
across the lobe within 10 ms through cholinergic local neurons.

Yaksi and Wilson 2010 (doi:10.1016/j.neuron.2010.08.041, retrieved from
PubMed Central) recorded eLN-to-PN pairs: blocking chemical transmission
with cadmium did not weaken PN responses, mecamylamine had no effect, and
the connections were completely abolished in shakB2 gap-junction mutants.
Coupling coefficients were reported as small.

Declared correction, applied by rule from the retained annotation:

- source cells: annotation class ALLN with consensus transmitter acetylcholine
- target cells: annotation class ALPN
- every edge from a source to a target gets chemical weight zero

The electrical coupling that replaces it is not modeled, because its
coefficient is reported only graphically and modeling it would require an
invented number. This is a declared lower bound on lateral excitation.
eLN-to-inhibitory-LN transmission, which the same recordings found largely
chemical, is unchanged. Stage 1 depression stays on. A no-depression control
with the same edge rule separates the two changes. Calibration targets and
their exclusion of any conditioning outcome are unchanged.

## Stage 2 declaration, September 13, 2026: adaptation constants from Seki et al. 2010

Written before the evaluation run. Source: Seki, Rybak, Wicher, Sachse and
Hansson 2010, J Neurophysiol 104:1007-1019, doi:10.1152/jn.00249.2010,
Table 1 (user-supplied PDF, not committed). "Spike adaptation" is the number
of spikes in the first 500 ms after the first spike divided by the number in
the first 1,000 ms under constant current: 60.5 percent (Krasavietz class 1,
n = 5), 62.3 (Krasavietz class 2, n = 6), 96.1 (NP1227 class 1, n = 8) and
88.3 (NP2426 class 1, n = 4). Plotted firing rates lie between 10 and 60 Hz.

Fit ([script](../../scripts/fit_adaptation.py)): one isolated model cell with
the kernel's exact equations, constant current fixed so the unadapted cell
fires at 30 Hz, adaptation time constant fixed at 500 ms (the measurement
window), increment b solved by bisection to the target ratio. The ratio is
quantized by the small spike counts, so fits are coarse.

- Primary, lower bound: least adapting measured class, 60.5 percent, gives
  b = 0.230 (achieved 61.1 percent, 18 spikes in the first second).
- Alternate: n-weighted mean over the 23 quantified cells, 78.2 percent,
  gives b = 1.256 (achieved 66.7 percent, 6 spikes; the target is not
  reachable at 30 Hz with more than five spikes).

Both run with the eLN rule, no depression, source weight and signs. Nothing
else changes. Targets and their exclusion of any conditioning outcome are
unchanged.

## Measured coupling declaration, September 13, 2026

Written before the evaluation run. Sources, each verified by DOI and read
in full text or inspected as a figure:

- Yaksi and Wilson 2010, Neuron 67:1034-1047, doi:10.1016/j.neuron.2010.08.041
  (PubMed Central full text and Figure 4 image). eLN-to-PN coupling ratio
  about 0.012 for depolarization, 0.003 for hyperpolarization, abolished in
  shakB2; PN-to-eLN about 0.033 and mostly cadmium-sensitive. Graphical
  estimates from the bar chart, no source data table.
- Huang, Zhang, Qiao, Hu and Wang 2010, Neuron 67:1021-1033,
  doi:10.1016/j.neuron.2010.08.025 (user-supplied publisher PDF; identity
  checked on page 1; Figure 4 extracted and inspected). eLN-to-eLN: response to
  a 100 ms step with several spikes 1.4 to 2.6 mV in ten pairs, both
  directions (Fig. 4B); coupling ratio about 0.025 hyperpolarizing and 0.027
  depolarizing (Fig. 4D); spike-triggered average of a single presynaptic
  spike about 0.5 to 1.2 mV, beginning before the spike (Fig. 4F). Text:
  eLN-to-PN 100 ms response about 0.9 mV, PN-to-eLN about 0.6 mV; eLN-to-PN
  largely gap-junctional, PN-to-eLN predominantly cholinergic.

Proxy equivalents (peak 0.157 mV per unit of weight): eLN-to-PN 0.6 mV per
spike is 3.8 units; eLN-to-eLN 0.8 mV per spike (midpoint of the graphical
range) is 5.1 units, against the source graph's mean 10.25 units (1.6 mV).
Both are applied per edge by the same class rule (ALLN with consensus
acetylcholine; ALPN targets for the first, ALLN-acetylcholine targets for
the second). Source signs, Seki-fitted adaptation (b 0.230, 500 ms), no
depression. Control: eLN-to-eLN zero. Graphical estimates carry about
plus or minus 50 percent; this is recorded, not tuned.

## Adaptation refit to the coupled cells' own recordings, September 13, 2026

Written before the run. Huang et al. 2010 Figure 1 (user-supplied PDF, image
inspected): type I krasavietz eLNs, the electrically coupled ones, respond to
a step current with initial spike frequency about 65 Hz in the first 150 ms
(Fig. 1C, n = 52, graphical median), a burst of roughly 10 spikes, then sparse
spiking of roughly 7 Hz for the rest of the step (Fig. 1A trace, graphical).
The Seki ratio fit at 30 Hz under-constrains this. A two-feature grid over
(tau, b) with one isolated model cell at 65 Hz initial rate gives tau 1400 ms,
b 0.5: 8 spikes in 150 ms and 10 Hz late. Declared as the universal
adaptation for the next run, with the measured gap coupling and spikelets.

## Slow inhibition declaration, September 13, 2026

Written before the run. Wilson and Laurent 2005, J Neurosci 25:9069-9079,
doi:10.1523/JNEUROSCI.2070-05.2005 (PubMed Central full text; Figure 2
image inspected): in projection neurons picrotoxin blocks 46 +/- 5 percent of
the GABA-evoked hyperpolarization (n = 14) and CGP54626 blocks the rest
(97 +/- 2 percent of the remainder, n = 5); in local neurons picrotoxin
blocks 98 +/- 3 percent (n = 6). Figure 2C3: the CGP-sensitive component
peaks roughly 400 ms after the picrotoxin-sensitive one and returns to
baseline over about one second (graphical, GABA puff, plus or minus 50
percent). Declared: every edge from a consensus-GABA cell onto a class ALPN
cell delivers 54 percent of its weight into a second synaptic variable with a
400 ms time constant; local neurons and all other targets keep the 5 ms
variable, as measured. Implemented in the damped kernel as term 4; with
fraction 0 the kernel is unchanged (parity test).

## Resting drive declaration, September 13, 2026

Written before the run. The proxy has had no input at rest, so its only
resting state is exact silence, which no recording supports (targets in
docs/research/2026-09-13-whole-brain-targets.md: PN 3 to 5 Hz, MBON-gamma1pedc
5 to 10 Hz, KC about 0). Olfactory receptor neurons fire spontaneously;
Bhandawat and Wilson 2007 Figure 2b and 2c show about 5 to 10 Hz before
odor onset (graphical). Declared: every antennal ORN receives a constant
current whose isolated-cell rate is drawn once, uniformly between 5 and
10 Hz, seed 0. The draw desynchronizes the cells; it is not a noise model.
Per-receptor spontaneous rates (Hallem and Carlson 2006) are unresolved
and would replace the uniform draw when obtained. Other sensory classes
keep zero drive until their spontaneous rates are sourced.

## Inhibitory reversal floor, September 13, 2026

Written before the run. In the resting configuration the driven glomerulus's
projection neurons were held 80 mV below rest by the slow inhibitory
variable, because the source LIF's synapses are currents without a reversal
potential. Wilson and Laurent 2005 measured GABA hyperpolarizing PNs from
the -39 mV threshold to -56 mV; Gouwens and Wilson 2009 place PN rest near
-60 mV. Declared stand-in: no synaptic input may drive a membrane below a
floor 15 mV under rest in real units (about -75 mV, the chloride reversal
range), scaled by the proxy's 7-of-20 threshold distance to 5.25 under its
-52 rest, i.e. -57.25. With the floor unset the kernel is unchanged (parity
test). A conductance-based inhibition is the full treatment and remains open.

## Antennal-lobe inhibition structure, September 13, 2026

Written before the run; measurements in
docs/research/2026-09-13-presynaptic-inhibition.md. (1) Postsynaptic slow
conductance capped at G_max 0.44 relative to leak, the value whose resting
effect equals the measured 4 to 5 mV depolarization when both GABA receptors
are blocked (Nagel 2015, graphical; 1.6 model units at the 7-of-20 scale).
(2) Presynaptic divisive factor on every ORN outgoing edge,
f = 0.25 + 0.75/(1 + (L/7.2 Hz)^1.5), L the antennal-lobe local neuron
population rate per cell through a 25 ms rise and 1.5 s decay (Olsen and
Wilson 2008 time course; Nagel 2015 rise; Olsen 2010 exponent). 7.2 Hz is
set so that the measured odor-evoked LN population peak of about 25 Hz
yields the measured 30 to 40 percent transmission. Per-glomerulus
saturation (Root 2008) is not yet modeled. With the factor absent the kernel
is unchanged (parity test).

## Graded APL declaration, September 14, 2026

Written before the calibration sweep. APL is non-spiking with graded,
localized inhibition (Amin et al. 2020, doi:10.7554/eLife.56954). Declared
model: APL never crosses threshold; every 0.1 ms tick each of its outgoing
edges delivers weight times rate times max(v - rest, 0), with rate the one
undetermined scale (release per unit depolarization per ms). Calibration
targets, both physiological and neither a learning outcome: Kenyon cell
responders 5 to 10 percent per odor (Lin 2014, Honegger 2011) and
MBON-gamma1pedc resting rate 5 to 10 Hz (Hige 2015), with Kenyon cell rest
near 0 as a check. Sweep rates 0.002 to 0.05 on the calibrated lobe
(`olfactory-route-rest-lnprior` with APL graded); the value meeting both
targets, or the nearest, becomes the declared scale.

Sweep result (September 14, 2026, outputs/apl-graded/sweep.json): release
scales 0.0005 to 0.05 give Kenyon cell responders 1 to 5 percent and MBON
rest 0.7 to 3.5 Hz; APL's own depolarization rises as the scale falls, so
the feedback loop holds total inhibition nearly constant and the targets
cannot be reached by the scale alone. Declared scale: 0.0005, nearest to
both targets and the first at which MBON11 responds to an odor (18 spikes
to ORN_VA6). Kenyon cell fraction remains at the lower edge of the measured
range; recorded as a residual.
