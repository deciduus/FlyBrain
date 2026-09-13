# Declared interface: an olfactory door for the physical arena

September 13, 2026. Written before any code in `flybrain/odor_world.py` ran.
This declares how odor in the arena world becomes current on olfactory receptor
neurons (ORNs) of the retained 166,700-neuron MaleCNS graph. It is the
olfactory counterpart of the [landmark vision](../../flybrain/landmark_vision.py)
door: world geometry and body pose in, a current vector out, nothing else. No
learning rule, decoder, reward, action or cue label takes part. No full-brain
simulation is scheduled by this document; the module is exercised only by unit
tests on small synthetic index arrays. Every DOI below was verified through
PubMed before it was written here.

## 1. Odor sources and the plume model

An odor source is a position in arena millimetres, an odorant identity, an
emission rate Q (arbitrary units per second; no unit calibration to vapor
pressure is claimed), a diffusivity D (mm^2 per second) and a source radius r0.

Declared plume: the steady state of the diffusion equation for a continuous
point source in still, unbounded air,

    C(r) = Q / (4 pi D r),  clamped to C(r0) for r < r0.

This is the classical continuous-point-source solution (Crank, *The
Mathematics of Diffusion*, 2nd ed., Oxford, 1975, chapter 3; textbook, no DOI).
Diffusion is linear, so several sources superpose by addition; concentrations
of the same odorant from different sources are summed. The model has no wind,
no turbulence, no floor reflection and no time dependence. It is chosen because
it has exactly one physical constant per source (D) and because a wind-driven
Gaussian plume would need Pasquill-Gifford dispersion constants that we have no
fly-arena measurement for. The still-air assumption is a declared limit: real
plumes reaching flies are intermittent (Gorur-Shandilya et al. 2017,
doi:10.7554/eLife.27670). D is declared per source in the benchmark; no value
is fitted.

## 2. Odorant to ORN type mapping

The retained graph annotates 2,635 olfactory sensory neurons with 53 types of
the form `ORN_<glomerulus>` (annotation column `type`), a root side (`rootSide`:
R 1,343, L 883, unknown 409) and an entry nerve (`entryNerve`: antennal nerve
2,451, maxillary-labial nerve 184). Types come from
`.runtime/brain/data/annotations.feather` joined to the graph ids in
`.runtime/brain/source/outputs/doom/malecns_v1/graph.npz` on `bodyId`.

The intended receptor mapping is the DoOR 2.0 consensus response matrix
(Munch and Galizia 2016, Scientific Reports, doi:10.1038/srep21841), which
aggregates published odorant responses per receptor. That dataset is not
available offline in this environment and was not fetched. **The mapping below
is therefore the declared minimal fallback: two odorants, each with one
published dedicated glomerulus.** It is marked as such in code and in the
benchmark, and it is the first thing to replace when DoOR is obtained.

| Odorant | Receptor | Glomerulus type in graph | Cells | Sources |
| --- | --- | --- | ---: | --- |
| 11-cis-vaccenyl acetate (cVA) | Or67d | `ORN_DA1` | 204 | Or67d ORNs detect cVA and mediate its behavioural effects (Kurtovic, Widmer and Dickson 2007, doi:10.1038/nature05672); Or67d ORNs target DA1 (Couto, Alenius and Dickson 2005, doi:10.1016/j.cub.2005.07.034) |
| carbon dioxide | Gr21a + Gr63a | `ORN_V` | 55 | CO2 activates only the V glomerulus among 27 odorants tested (Suh et al. 2004, doi:10.1038/nature02980); Gr21a and Gr63a together confer CO2 sensitivity (Jones et al. 2007, doi:10.1038/nature05466) |

Hallem and Carlson 2006 (doi:10.1016/j.cell.2006.01.050) is the primary
electrophysiological tuning dataset behind DoOR and is the reference for the
general claim that most fruit odorants activate several receptor types; that is
why the two-odorant fallback must not be read as a general odor code.

Odorants sharing a glomerulus would have their concentrations added before
transduction; this cannot happen in the two-odorant mapping and mixture
interactions are not modelled.

## 3. Transduction: concentration to ORN drive current

Two declared steps.

Concentration to firing rate: `rate(c) = RATE_MAX * c / (c + K)`, a saturating
first-order binding curve (Hill exponent 1). Nagel and Wilson 2011
(doi:10.1038/nn.2725) found that ORN transduction dynamics were largely
explained by a simple kinetic model of ligand-receptor interaction; the exponent
1 is that model's steady state, declared, not fitted. K is the half-maximal
concentration in the same arbitrary units as Q/(4 pi D r); it is declared per
odorant in the benchmark and is the free parameter of this door. Gain control
and adaptation (Gorur-Shandilya et al. 2017) are not modelled.

Rate to current: the retained proxy is the Shiu et al. 2024 leaky
integrate-and-fire model (doi:10.1038/s41586-024-07763-9), whose authors drove
sensory neurons with Poisson input at 10 to 200 Hz. In this proxy an isolated
cell under constant current I fires at `1000 / (2.2 + 20 ln(I / (I - 7))) Hz`
for I > 7 (already used by the olfactory-route probe: 15 units gives 68 Hz).
The door inverts that relation exactly:

    x = (1000 / rate - 2.2) / 20,   I = 7 e^x / (e^x - 1).

RATE_MAX is 200 Hz (I = 53.6 units). Rates below the source's 10 Hz floor
(I = 7.05 units) map linearly to subthreshold current, `I = I(10 Hz) * rate / 10`,
so that zero concentration gives zero current and the map is continuous; a
subthreshold current fires no isolated cell. Constant current replaces Poisson
input, as in every olfactory probe so far.

## 4. Bilateral sampling from the body pose

Olfactory sensilla of the adult sit on the third antennal segment, the
funiculus, and on the maxillary palps (Stocker 1994, doi:10.1007/BF00305372).
The body pose therefore supplies two world positions, the left and right
funiculus. In the FlyGym body these are the MuJoCo bodies `l_funiculus` and
`r_funiculus` (body model of Wang-Chen et al. 2024, doi:10.1038/s41592-024-02497-y);
a helper reads them from a live simulation and is untested here because no body
runs in this sprint. Concentration is evaluated at each funiculus.

Assignment by annotation, no hand selection:

- `rootSide` L cells of a glomerulus type receive the left funiculus rate;
  R cells the right.
- `rootSide` unknown cells (409 of 2,635) receive the rate at the mean of the
  two concentrations. Declared; no anatomical basis.
- `entryNerve` MxLbN cells (184; palp sensilla) receive no current: the palps
  are not sampled. Declared limit, recorded in the output.

Bilateral input is the animal's own arrangement (Louis et al. 2008,
doi:10.1038/nn2031, larval bilateral chemotaxis). Whether the resulting
left-right difference can be read by the retained graph is not claimed.

## 5. Output contract

A C-contiguous float32 vector over all graph neurons, zero except on the driven
ORN indices, accepted unchanged by `flybrain.conditioning.step_with_current`.
Each call returns a record with the model name, per-source distances,
concentrations, per-glomerulus rates and cell counts, the mapping status and
the declared limits, so that a run log can show every human-supplied number.

## Not done here

No calibration against Kenyon cell sparseness, no plume with wind, no palps,
no adaptation, no DoOR matrix, no full-graph run. Each is a separate declared
step.

## 6. Temporal transduction, September 13, 2026

Written before the dynamics code ran. Reason: the calibrated brain now
settles after every odor, but a constant current switched on in one 5 ms bin
made 82 percent of Kenyon cells fire in the first 200 ms. Real ORN firing
follows the odor time course through measured transduction kinetics with an
onset transient and adaptation. Two sources, both read in full text; every
number below is either printed in the source or marked as a graphical estimate.

### Receptor stage: adaptive two-state Or-Orco model

Gorur-Shandilya, Demir, Long, Clark and Emonet 2017, eLife 6:e27670,
doi:10.7554/eLife.27670 (PMC5524537; author PDF from the eLife CDN, Methods
"Modelling" and Figure 8 legend). Fraction a of active receptor complexes and
free-energy difference epsilon:

    da/dt = (1 - a) w+(S, eps) - a w-(S, eps)                          (their eq. 1)
    w+(S, eps) = S/(S+Koff) * alpha/(1+exp(eps+log(Kon/Koff))) + Koff/(S+Koff) * alpha/(1+exp(eps))
    w-(S, eps) = S/(S+Kon)  * alpha/(1+exp(-(eps+log(Kon/Koff)))) + Kon/(S+Kon) * alpha/(1+exp(-eps))
    d eps/dt = beta (a - a0),  eps >= eps_L                             (their eq. 2)

Printed constants (Figure 8 legend): alpha = 12.5 per s, beta = 1.26 per s,
eps_L = 0.86, Kon = 0.1 V, Koff = 400 V (PID volt units of their delivery).
a0 = 1/2 (Figure 8 supplement 1 legend). Their Figure 3 supplement 2 states
the input nonlinearity as a Hill function with n = 1, which is also the
static rule of section 3. The steady state of eq. 1 with adaptation gives
gain inversely proportional to the mean stimulus (Weber-Fechner, exponent -1
measured in their Figure 3) and a slowdown of transduction with background
(their Figure 7). Text values used only as checks: mean adaptation acts on
the preceding 300 ms of stimulus; variance gain control within about 130 ms;
1 mV of LFP corresponds to about 10 Hz of firing.

Integration: 0.5 ms substeps; eq. 1 advanced exactly for rates held fixed
within a substep; eq. 2 by forward Euler with the lower bound applied.

Unit declaration: the plume's arbitrary concentration unit is identified with
the PID volt of that delivery system, so Kon and Koff apply unchanged. This is
a declared identification, not a calibration; Q in the benchmark is in the
same unit.

### Spike stage: differentiating filter

Nagel and Wilson 2011, Nature Neuroscience 14:208-216, doi:10.1038/nn.2725
(PMC3030680, text and figure pages). Text: the odor-to-LFP filter has a single
lobe of 105 ms half-width and under 10 ms latency; the LFP-to-spike filter is
biphasic, positive lobe followed by a larger negative lobe, so the spike rate
tracks the slope of transduction and stays above baseline during a maintained
response; the fastest responses peak in under 30 ms and end in under 200 ms;
LFP rise times to plume events are 28 to 32 ms (Figure 8e legend). Figure 3e,
read from the PMC figure image (graphical): the two lobes are about 40 ms
apart on a -200 to 200 ms lag axis, with peak magnitudes of roughly +8 and
-12 spikes per s per mV; the recorded firing to a 1.7 s pulse (Figure 3f)
peaks near 200 Hz and plateaus near 100 Hz.

Declared filter, in the transduction-positive sign convention:

    x(t) = (a(t) - a_rest) / (1 - a_rest),   a_rest = 1 / (1 + exp(eps_L))
    slow(t) = low-pass of x with tau_s = 40 ms
    rate(t) = RATE_MAX * clip(x - rho * slow, 0, 1),   rho = 0.5

tau_s = 40 ms is the graphical lobe separation; rho = 0.5 gives a
peak-to-plateau ratio of 2, the graphical ratio of Figure 3f. Both carry
about plus or minus 50 percent. The output nonlinearity is threshold-linear
(their N) with the declared gain that full activation gives RATE_MAX = 200 Hz
(Shiu et al. 2024 range); spontaneous firing is not modelled. Rate to current
is section 3's exact inverse, unchanged.

### Odor pulse time course at a fixed point

Transient continuous-point-source solution of the diffusion equation in still
air (Crank 1975, chapter 3; textbook, no DOI):

    C(r, t) = Q / (4 pi D r) erfc(r / (2 sqrt(D t))),  t > 0

A pulse is the on-solution minus the same solution started at offset
(linearity). The rise and fall are governed by diffusion over the sampling
distance r with the declared diffusivity D, not by an instantaneous step or
by a delivery device. Their delivery devices (valves switched in 20 to 100 ms;
Nagel: pulse "slightly smoothed by our odor delivery device") are not
modelled.

### Probe replacement helper

`pulse_current_series(receptors, orn_type, onset_ms, duration_ms,
peak_rate_hz, step_ms)` returns one float32 current vector per bin for one
antennal ORN type, both sides and unknown-side cells alike, with the diffusion
pulse at a declared distance (default 1 mm, D 5 mm^2/s) whose amplitude is
found by bisection so that the transduction's peak rate equals
`peak_rate_hz`. That inversion fits nothing; it chooses the concentration
scale that the declared model needs for the requested peak. The existing
olfactory probe can substitute this series for its constant-current schedule.

### Not measured here

The lobe timing and lobe ratio are graphical estimates. The activity-to-rate
gain, the unit identification and the sampling distance are declared. No
full-brain run was made; whether the time course reduces the Kenyon cell
onset burst is the next measurement.

### Computed properties of the declared model (model outputs, not measurements)

Isolated cell, 5 ms bins, concentration step held constant: at 0.2 V the rate
is 2 Hz in the first bin, 16 Hz at 50 ms, 31 Hz at 200 ms, peak 36 Hz at
650 ms, 31 Hz at 5 s; at 2 V: 3, 25, 55, peak 81 Hz at 940 ms, 51 Hz at 5 s;
at 40 V: 4, 31, 67, peak 98 Hz at 1.4 s, 89 Hz at 5 s. With eps at its lower
bound the activation and inactivation rates sum to about 4.2 per s, so the
receptor time constant is about 240 ms; the graphical 40 ms spike filter only
mildly sharpens that rise, and return to a0 takes many seconds at beta = 1.26
per s. The onset is therefore graded over hundreds of milliseconds rather than
a one-bin step; whether that is enough to remove the Kenyon cell onset burst
is the next measurement. The probe helper with the olfactory-route timing
(onset 500 ms, 1,000 ms pulse, 68 Hz peak, 1 mm, D 5 mm^2/s) needs a source
scale of 77.5 V-units (peak concentration 0.93 V) and yields 0, 10, 41, 62,
68, 31 and 8 Hz at 5, 50, 200, 500, 1,000 ms after onset and 500 and 1,500 ms
after offset.
