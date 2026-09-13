# Research branches: one active foundation, two documented horizons

Planning note, updated September 13, 2026. These are research directions for a shared
program of experiments. They are not Git branches, new tasks, product promises,
or evidence that a capability already exists.

The [persistent organism goal](organism-goal.md) records the accepted full
objective, its three levels, current evidence and missing capabilities. The
experiments below are steps toward that objective; they do not replace it.

The present FlyGym/MuJoCo scene is useful supporting machinery: it provides a
repeatable body, environment, and measured consequences. Its existing hybrid
locomotion controller is a conventional motor controller, not a brain model,
an LLM, or a learning system in this project.

## At a glance

| Branch | Status | Central question | Near-term standard |
| --- | --- | --- | --- |
| 1. Grounded biomimetic controller | **Active** | Can a specified neural/body loop account for behavior under intervention? | A measured loop that can succeed, fail, and be compared with controls |
| 2. Transfer to software tools | Documented for later | Does a bounded controller retain or acquire useful competence through a new adapter? | Competence measured separately from the adapter's contribution |
| 3. Alien scientist / space chemist | Documented speculative | Which unfamiliar scientific hypotheses generate useful, testable research programs? | Known-physics surrogate tasks and explicit falsification paths |

The branches share an interest in persistent state, action, consequences, and
revision. They do not share an automatic claim of general intelligence. Work
from branch 1 earns reuse only when its mechanism and evidence travel with it.

## 1. Grounded biomimetic neural/body controller

**Status: active.** This is the current research priority.

The priority is now explicit: build biomimetic AI around measured MaleCNS
connectivity and explore its capability frontier. First reproduce a whole
retained-graph neural runtime with declared dynamics and graph coverage.
Natural fly responses provide validation targets; they do not cap the later
tasks we may investigate. The [brain-first shortlist](research/brain-first-shortlist.md)
is the current selection and experiment plan. Reduced circuits remain useful
comparators or targeted interventions, not a required replacement for this
whole-connectome starting point.

The aim is to make a defined biological hypothesis operate inside an embodied
loop, then determine what the loop explains. The question is not whether a fly
can be made to move attractively. It is what sensing, internal state, feedback,
and adaptation contribute when their roles are named and tested.

### Working loop

```mermaid
flowchart LR
    E[World, target, or perturbation] --> S[Specified sensory encoding]
    S --> N[Neural or dynamical internal state]
    N --> A[Bounded action interface]
    A --> B[Body and physics]
    B --> F[Measured feedback]
    F --> S
    F --> N
    P[Documented plasticity rule, if any] -. changes .-> N
```

The body supplies contact, motion, and environmental consequences. It does not
by itself supply a neural explanation. The current gait controller can remain a
motor prior while an experiment tests a higher-level controller, a residual
controller, or a selected neural circuit. Any inherited coordination must stay
visible in the account of what was achieved.

### Required ingredients for an experiment

- **Sensing:** define what is sampled, its units, timing, noise, and what the
  controller cannot observe. A synthetic cue is acceptable when labeled as a
  synthetic cue.
- **Internal state:** specify state variables, their update rule, initialization,
  and whether they persist through missing or conflicting input.
- **Feedback:** identify how action changes the body and how body/world results
  return to the controller. Test delayed, absent, or misleading feedback when
  that distinction matters.
- **Plasticity:** name the parameters that can change, the learning signal, the
  time scale, and a no-plasticity comparison. Do not call fixed parameters
  learning.

### Scientific questions to earn

Start with a narrow mechanism and a result that could go either way: orientation
from landmarks and movement feedback, cue-to-action association, or recovery
from a controlled mechanical perturbation. Compare the proposed mechanism with
matched alternatives such as a fixed rule, a shuffled wiring pattern, and a
conventional trained controller under the same observation and action limits.

Causal testing begins with our experimental design. Intervene on a sensory
channel, a recurrent connection, a state variable, or a feedback path; then
predict which observable should change and which should not. This does not yet
establish causal reasoning by the controller, which needs its own predictions
and tests of competing mechanisms. A successful
trajectory alone is weak evidence if an unexamined adapter, gait prior, or
hand-authored rule supplied the critical behavior.

Free-energy principle and active-inference ideas are candidate explanatory
frameworks, not defaults. They become useful only after a particular generative
model, belief/state variables, action mapping, update rule, and discriminating
prediction are specified. Evidence should be able to favor or reject that model
against a simpler controller and other declared alternatives.

The earlier [controller protocol](controller-research.md) provides a headless
push/corrective-output benchmark for the existing body adapter. Brain-engine
selection and neural measurements proceed independently of further body work;
no active-inference controller is implemented yet.

### Exit criteria for a reusable result

A branch-1 component earns reuse when it has a documented interface, a
reproducible trial protocol, a provenance record for its biological assumptions,
and held-out evidence that distinguishes its mechanism from its controls. The
result may be modest: a well-tested internal heading variable or a bounded
adaptive correction is more useful than an unexamined claim of a whole brain.

### Later physical embodiment and robotics

A functional robotics model is a possible extension of this branch. Its shared
foundation is a specified body interface: joint frames and ranges, mass and
inertia with units, actuator effort and speed limits, sensor placement and
sampling, contact response, and the delay between sensing and action. These
properties should remain inspectable when visual materials or meshes change.

The next wing study tests an articulated mechanical model independently of the
working walking experiments. A movable wing establishes articulation; air forces,
stability, and flight control require separate measurements. Blender is reserved
for a focused geometry/material inspection once that model is ready, with physical
parameters retained alongside visual assets.

An eventual robot would need its own feasible actuator and sensor specification,
power budget, calibration and hardware trials. Current fly geometry and joint
control are inputs to that design investigation, not a robot-ready specification.

### Antennae as a future sensing and action branch

The user identified antennae as future scope on September 13. Treat this as a
functional embodiment study: specify attachment frames, articulation and motion,
then test how sensor pose changes the available observations. Candidate studies
include odor sampling, contact and airflow-related mechanical sensing. Select
their transduction models, sensory cell populations and neural interfaces from
biological evidence before implementation; these capabilities are not supplied
by the present visual proxy or an ornamental antenna mesh.

Keep each modality separable in the benchmark. Preserve physical units, sensor
location, latency, noise and adaptation assumptions. Test stationary versus
movable sensors and missing or conflicting cues before attributing an advantage
to active sensing. This remains future scope while the visual/body baseline and
minimal landmark arena are established.

## 2. Transfer to a non-LLM software/tool harness

**Status: documented for later.** This branch does not begin by attaching the fly
to Ergod, a coding agent, a shell, or a broad tool surface.

Its question is whether a controller developed through the grounded loop can
retain or more efficiently acquire competence in a bounded abstract setting.
The harness supplies observations, actions, memory storage, and task rules. It
does not prove that the controller understands language, plans generally, writes
code, or can operate arbitrary tools.

Begin with small changing-resource tasks: observe a limited state, keep relevant
information across time, choose from an explicit action set, and receive a
scored consequence under a fixed budget. Measure success, sample efficiency,
robustness to changed layouts, and what transfers without retraining. Report the
same task with a newly initialized controller and with each proposed reuse
component removed.

Adapter-supplied intelligence must be counted. Retrieval, language parsing,
planning, hand-authored task solvers, privileged state access, and tool-choice
logic belong in the adapter column unless they are part of the evaluated
controller. An Ergod connection remains a later integration possibility, not a
current implication of the fly prototype.

No result in branch 1 naturally entails scientific reasoning, general software
competence, or coding ability. Those would require their own tasks, baselines,
and evidence.

## 3. Alien scientist / space chemist

**Status: documented speculative.** This is a playful but serious exploration
lane for asking unfamiliar scientific questions across astrobiology,
biochemistry, materials, propulsion, and novel engineering.

The imagined role is a fly-like investigator that proposes explanations,
chooses experiments, and revises its models. Specific interests include reported
UAP propulsion or propellant ideas, unfamiliar biochemistry, possible alien
ecologies, and engineering beyond vehicles. These are research prompts. The
"alien scientist" perspective gives us room to question familiar assumptions
and to state exactly which ones a new hypothesis changes.

Validate the research method first on known-physics surrogate tasks. Examples include searching a simulated
chemical reaction space under conservation constraints, proposing material
tradeoffs from supplied property data, or comparing propulsion concepts under
declared energy and momentum budgets. These tasks can reward hypothesis
generation, experiment selection, and revision. Carry a calibrated method into
unknown cases afterward; the baseline supplies a check on the method, not an
upfront limit on which hypotheses may be explored.

Keep open hypotheses separate from observations, sources, derived quantities,
and simulation outputs. A promising idea should carry provenance, assumptions,
units, controls, and a mathematical or computational falsification route. When
real-world claims are involved, the research record should say what evidence
would distinguish the idea from ordinary explanations or modeling error.

This branch is allowed to be imaginative. Its standard is not premature
certainty; it is a trail from a surprising question to a checkable calculation,
experiment, or surrogate benchmark.

## Shared substrate and evidence discipline

All branches benefit from a small common substrate: versioned state, explicit
observations and actions, bounded environments, reproducible seeds, logged
interventions, and comparable baselines. The substrate should make it easier to
inspect a claim, not quietly insert the answer.

For each experiment, record the question, mechanism, inputs, outputs, inherited
competence, changed parameters, comparison conditions, outcome measure, and
exit condition. Preserve negative results and failed predictions; they narrow
the next model more usefully than an attractive demonstration alone.

Branch 1 is active because measured fly connectivity and physiological
reference tests give the program an empirical anchor. Branches 2 and 3 remain design spaces without
pulling attention away from that anchor. Their turn comes when a bounded,
evidence-bearing component is ready to be reused or challenged elsewhere.
