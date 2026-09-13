# Persistent biomimetic organism: project objective

Accepted September 13, 2026. This document preserves the full project objective
and distinguishes it from the smaller experiments used to reach it.

**Paused by the user, September 13, 2026.** Finish and record the current
conditioning sprint, then stop autonomous work. The objective remains intact
and incomplete. See the [sprint status and restart backlog](sprint-status.md).

Build a biologically grounded artificial organism: a persistent brain-body
system that develops useful capabilities through experience, then investigate
how far those capabilities extend. Measured fly connectivity anchors the model.
Natural fly behavior supplies initial validation targets; unfamiliar bodies,
tools and bounded scientific environments extend the eventual research scope.

The objective has three levels. None is complete today.

The [anatomical architecture](anatomical-architecture.md) records the user's
outside-in approach: physical interaction and anatomical limits constrain
sensing, neural dynamics and learning, with engineered behavior kept explicit.

## 1. An integrated organism

Vision, antennae, body sensation, legs and wings participate in one feedback
loop. Neural/internal state influences action, and action changes subsequent
sensory input. Biological grounding must help explain the behavior as well as
the anatomy.

Evidence needs to cover each claimed sensory and motor channel: anatomical
identity, physical mounting and motion, units, dynamics, timing, and a tested
mapping between sensory input, neural state and action. Controlled removal,
delay or conflict in a channel should test its proposed contribution. A useful
integrated milestone would be one continuing individual responding to changed
sensory and mechanical conditions across multiple behaviors, with the predicted
deficits under corresponding interventions.

The measured MaleCNS graph and physical body are starting assets. The current
uniform neural dynamics, retinal rays, gait coordination and neural-to-gait
adapter are supplied model choices. Each can remain a declared comparator
while a better biological account is developed. Articulated geometry by itself
does not establish sensory transduction, aerodynamic forces or natural muscle
control.

## 2. An organism that learns

The same individual acquires associations, retains useful information, adapts
to disturbances and unfamiliar surroundings, and changes behavior with
experience. A substantive milestone is acquisition, delayed retention without
the teaching signal, and useful application under changed conditions.

Keep three kinds of state explicit:

- Dynamic state: neural activity, sensory adaptation and controller state that
  continue across steps and may decay without further input.
- Plastic state: declared parameters changed by experience, with the update
  rule, affected anatomical elements and learning signal recorded.
- External persistence: saved simulator/model state and experiment logs.
  Restoring an exact checkpoint preserves computation; it does not demonstrate
  that the organism learned or can retrieve an experience.

The learning experiment needs frozen-plasticity, unpaired/sham outcome,
state-reset and parameter-reset comparisons. Training and evaluation conditions
must remain separate, with acquisition, retention, reversal and transfer
reported individually. A prewritten action rule or privileged environmental
state cannot silently supply the claimed learned skill.

## 3. A capability frontier

Challenge the resulting system with a different body, robotic actuators, a
small tool interface and eventually bounded scientific environments. Measure
what transfers, what must be relearned, and how much capability the adapter
supplies. A software-task success alone does not establish transfer from bodily
experience; compare against fresh and appropriately ablated controllers under
the same information, action and training budgets.

The Ergod worker direction begins with explicit non-language observations and
actions, persistent controller state and scored consequences. Language parsing,
retrieval or planning supplied by another model must be counted separately.
The alien-scientist direction begins with known-physics tasks that test
hypothesis choice, experiment selection and revision before unfamiliar research
questions. Robotics additionally needs a feasible physical specification and
hardware evidence, beyond a simulated mesh.

## Current evidence and missing work

| Requirement | Current evidence | Still needed |
| --- | --- | --- |
| Measured anatomical starting point | Retained 166,700-neuron MaleCNS graph with source accounting | Physiological justification and validation of the dynamical model |
| Physical sensory/action feedback | Landmark geometry and full body pose produce exact recorded retinal inputs; neural output drives the body through the existing gait adapter | Calibrated visual transduction, useful cue-dependent behavior and anatomical motor pathways |
| Body sensation | Physical observations and the gait's inherited contact feedback are available | Declared neural afferent mappings and intervention evidence |
| Wings | Separate tethered articulation probe has measured joint response | Forces, sensory feedback and neural wing control integrated with the organism |
| Antennae | Functional sensing/articulation branch documented | Anatomical mounts, sensory models, circuit interfaces and measured contribution |
| Continuous identity | Neural state persists during a running trial; two [fresh-process neural runs](findings/2026-09-13-neural-persistence.md) and two [whole-organism runs](findings/2026-09-13-organism-persistence.md) (brain, damping, plasticity, decoder, controller, body) match exactly | Full-graph brain and body in one process or one bridge-level file, live service save/resume, longer and more varied continuation tests |
| Learning and retention | [Isolated candidate plasticity and parameter persistence](findings/2026-09-13-conditioning.md) implemented and measured; all four plastic arms depress the full selected edge set, including without teacher current | A physiologically justified mechanism with timing/cue specificity, useful acquisition, delayed retention and changed-condition evidence |
| Transfer and capability exploration | Research branches and candidate bounded tasks documented | Measured competence and transfer with adapter contributions accounted for |

The [findings index](findings/README.md) is the evidence ledger. These status
descriptions must be updated from actual source and runs, not from completed
plans or a passing implementation test alone.

## Current work and decision sequence

1. The [tonic-input intervention](findings/2026-09-13-tonic-input.md) now records
   the model's dependence on imposed current. Use it to test alternative
   explanations while preserving the approximate baseline.
2. The exact neural save/restore boundary now includes pending delayed events
   and sensory-filter state. Extend that checked component to coherent body
   and controller persistence without implying learned memory.
3. Use biological evidence and intervention results to choose visual-geometry
   and neural-dynamics revisions as separate hypotheses. Physical eye axes,
   acceptance and adaptation constrain sensing beyond the current inferred UVs.
   Validate physiological responses and reserved behavior conditions;
   a controller gain adjustment is a separately declared engineering baseline.
4. Extend the physical feedback interface to justified bodily and antennal
   channels and wing mechanics, with contribution tests for each addition.
5. The first candidate plasticity attempt now records its failed timing and
   selectivity controls. Diagnose recurrent cue spread and teacher dynamics
   before changing the mechanism or promoting it into behavior. Acquisition,
   delayed retention, reversal and transfer remain required. This work need
   not wait for every appendage to be complete if its interfaces are explicit.
6. Reuse the resulting organism in unfamiliar bodies and bounded tool/science
   tasks. Report benefits, failures and the additional machinery supplied.

This sequence is evidence-led and can change. A successful small benchmark
does not complete the organism objective; a failed experiment should change
the next model or test rather than shrink the ambition. Free-energy,
active-inference and causal-reasoning ideas remain candidate explanations or
mechanisms with explicit comparisons.

The [branch map](research-branches.md) expands the longer horizons. The
[landmark guide](landmark-arena.md) describes the current experimental world.
