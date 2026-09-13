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
