# Brain-first design shortlist

**Decision date: September 13, 2026.** This plan is for biomimetic AI grounded
in a measured fly nervous system, with room to explore what that system can
do in unfamiliar environments. Natural fly responses are reference tests,
not a ceiling on the project. The original body viewer provides physical
simulation and a procedural gait; a separate neural service now supplies
whole-graph activity and an explicit connection into that gait. Learning is off.

**Execution update:** the whole-MaleCNS neural service now drives the walking
body through a declared adapter. Directional and physical-landmark experiments
are recorded in the [findings index](../findings/README.md). Graph import,
short input comparisons, exact repeated trials, and a small native/reference
correctness check also passed; see [runtime evidence](../brain-runtime-evidence.md).
The plan below preserves the selection reasoning and original experiment
sequence. Biological validation and plasticity remain incomplete. The
[organism goal](../organism-goal.md) records the current full objective.

## The foundation and the missing pieces

[Google and Janelia's MaleCNS release](https://www.research.google/blog/a-connectomics-milestone-mapping-the-complete-male-fly-brain/)
is the relevant new anatomical foundation: a complete adult male CNS map
covering the brain, optic lobes, and ventral nerve cord, approximately 166,700
neurons and 125 million synaptic contacts. The
[downloadable data](https://male-cns.janelia.org/download/) include measured
connectivity and annotations. They do not supply a complete executable mind
or a checkpoint containing the animal's learned experience.

The wiring makes this a strongly structured starting point. We still choose
neuron and synapse dynamics, interpret connection counts and transmitter
predictions, supply sensory signals, and translate neural output into effects.
Learning requires a specified plasticity mechanism. Those choices can be
constrained by fly experiments, exposed as hypotheses, and improved through
measurements. They are where much of this project's research belongs.

The [original-post audit](viral-posts-2026-09-13.md) separates each supplied
viral demo. No single verified platform explains all of them. Some have
inspectable connectome engines; others currently have only captions or author
descriptions. Lyra's clarification specifically describes one-track fitting
with some replay information and connectome-generated motion, a more useful
account than either “autonomous game mastery” or “just a recording.”

## Five leads per category

These are ranked leads, not 25 dependencies to install. Some supply measured
biology, some runnable models, and some supporting tools. Each linked category
ledger records the distinction and the remaining evidence or license gaps.

| Category | Five ranked leads | Current selection |
| --- | --- | --- |
| [Brain engines](../brain-engine-candidates.md) | 1. DOOMFLY; 2. Shiu et al. Brian2 reference; 3. Eon multi-backend model; 4. Fly64; 5. fruit-fly-lab | Audit and reproduce DOOMFLY's MaleCNS importer and neural CPU core. Shiu is a scientific/reference implementation, not the male dataset. |
| [Vision](vision-control-leads.md#vision-five-leads) | 1. FlyVis; 2. FlyGym compound-eye representation; 3. complete male visual inventory; 4. FlyWire visual parts list; 5. T4/T5 motion pathways | MaleCNS visual cells remain in the whole graph. Use empirical visual responses to test their modeled dynamics; FlyVis is a strong separately declared comparator or replacement. |
| [Learning and memory](learning-memory-leads.md) | 1. mushroom-body compartments; 2. central-complex persistent heading; 3. FlyVis recurrent dynamics; 4. Bennett et al. dopamine/prediction-error plasticity; 5. Jiang and Litwin-Kumar heterogeneous dopamine model | Add candidate plasticity to identified compartments after the fixed neural baseline is inspectable. Distinguish transient activity, persistent parameter change, and external records. |
| [Brain-to-body control](vision-control-leads.md#brain-to-body-and-control-five-leads) | 1. MaleCNS plus brain/cord circuit analyses; 2. DNa01/DNa02 steering; 3. central-complex steering architecture; 4. DNp09 and BPN/P9 descending programs; 5. FlyGym/flybody engineered control baselines | Start with a declared descending readout into the existing gait. Preserve the VNC in the graph; mapping it to real actuator mechanics is separate research. Cross-sex studies guide hypotheses, not silent neuron-ID substitution. |
| [Embodiment and testing](embodiment-testing-leads.md) | 1. neuPrint; 2. Neuroglancer; 3. FlyGym; 4. flybody; 5. MuJoCo | Inspect anatomy and profile the neural engine independently. Keep the working body and bench. Use flybody when a concrete wing experiment warrants it. |

**Additional frontier lead:** [FlyGM](https://lnsgroup.cc/research/FlyGM/)
studies learned graph computation constrained by fly connectivity and coupled
to body tasks. Its architecture and topology ablations are relevant to going
beyond fixed LIF dynamics. At this review its page says code is forthcoming;
it is a research comparison, not a reproducible dependency. Details and
reported training hardware are in the engine ledger.

## Provisional stack

```mermaid
flowchart LR
    D[Versioned MaleCNS connectivity] --> N[Whole retained graph with explicit neural dynamics]
    E[Body or bounded task] --> S[Declared sensory transform]
    S --> N
    N --> A[Declared neural readout and action transform]
    A --> E
    P[Candidate biological plasticity] -. changes selected parameters .-> N
    N --> O[Neural observations and experiment records]
    E --> O
```

DOOMFLY is the provisional engine source because its importer accounts for
selection losses and retains all published connections between its selected
MaleCNS neurons. Its CPU implementation avoids a CUDA requirement. This
does not establish biological fidelity or local speed. The precise revision,
selection policy, dynamics, and reuse terms are in the
[engine audit](../brain-engine-candidates.md).

The first FlyBrain integration should expose that neural core independently
of Doom. Its camera and game-action mappings are examples to inspect, not
requirements to inherit. Keep the source anatomical graph immutable; record
every derived weight, assumed sign, fitted constant, and graph transformation.
Smaller circuits remain useful for interpretation and differential tests
without replacing the whole retained graph as the starting target.

FlyVis must not be silently stacked onto optic-lobe neurons already present in
MaleCNS. An experiment must choose a separate comparator, a defined replacement
boundary, or an explicitly duplicated hybrid. The same rule applies to learning
and motor modules: identify what biological component they model and what
function remains supplied by the environment or adapter.

## What the EvoOrganismMod comparison changes

The [pinned private-code review](evo-organism-transfer.md) supports the user's
concern about rigidity: the observed action path dispatches named behavior
states into movement rules. In the five reviewed files, a neural forward
function exists but no caller places it on that path. This was a static
review, not a runtime diagnosis of the full game.

Carry forward the interest in persistent state, embodied consequences, and
population experiments. Rebuild their boundaries around observable neural
state and declared update rules. Avoid deciding an entire catalog of hunger,
combat, social, or exploration behaviors before asking what the circuit does.
The fly's measured wiring already contains biological structure; making it
“blank” by randomizing everything would discard the feature we want to study.

## Next bounded experiment

The next implementation milestone is a **whole retained-MaleCNS neural run
with inspectable input, activity, and readout**. It does not require a more
detailed mesh, flight, a new environment, or an Ergod adapter first.

1. **Import and account for the graph.** Fetch only the necessary official
   annotation, transmitter, and connectivity tables. Record versions, hashes,
   selected/excluded cells, connection counts, and contact counts. Keep raw
   anatomy separate from runtime parameters.
2. **Establish engine behavior.** Run fixed dynamics with seeded sham and
   population inputs. Record neural traces, repeatability, reset boundaries,
   and a differential check against reference equations. This checks the
   implementation; it does not by itself validate fly physiology.
3. **Choose a traceable biological response.** Verify the relevant male cell
   identities, state the expected effect before testing, and compare suitable
   input, pathway, and output interventions. If a proposed mapping cannot be
   supported, record that result and choose a better-supported probe.
4. **Profile the actual workload.** Measure load time, stepping speed, peak
   system RAM, CPU use, and any GPU/VRAM use. Repeat with the body and display
   to separate their costs. The future constraint is about 8 GB **VRAM** plus
   CPU/GPU headroom; system RAM has not been specified.
5. **Add a declared learning experiment.** Candidate mushroom-body plasticity
   gets fixed-parameter, transient-state-only, and persistent-learning controls.
   Cue reversal and reset/persist tests distinguish activity from learning.
   Preserve biological reference results while testing unfamiliar tasks.

Each bench attempt should carry an experiment question, graph/model hashes,
input and action mapping, state/reset policy, training exposure, intervention,
raw outcome, resource profile, and a finding with its limits. An unsuccessful
physiological match is useful evidence for revising the model; passing an
engine check must not be relabeled as passing a biological validation.

## Reuse and integration decisions

MaleCNS publishes CC BY data terms. The current DOOMFLY core is MIT;
FlyGym/flybody/MuJoCo publish Apache-2.0 code. These are the promising
reuse paths, with notices and exact selected artifacts tracked. FlyWire's
CC BY-NC data must not inherit commercial permission from a wrapper license.
Fly64 and fruit-fly-lab had no explicit code license at the reviewed commits;
they remain design references. GPL references are useful research leads, but
copying their implementation into a distributed product needs a deliberate
license decision. Full distinctions are recorded in the category ledgers.

The main research branch stays brain-centered. Software-tool transfer and the
alien-scientist direction remain documented in the
[three-branch map](../research-branches.md). A novel capability result should
say what the neural system learned, what the harness supplied, and what still
works when either contribution is removed. That leaves the ambition open
while making progress attributable.

**Work completed:** source/code comparison, original-post tracing, private-project
transfer audit, and design updates, followed by the authorized full-graph local
test. Official data and the pinned native engine are installed in an isolated
environment. No plasticity rule or brain-to-body integration was added.
