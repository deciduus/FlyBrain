# From a moving body to an adaptive fly

Planning note, September 12, 2026. The steps below are proposed experiments; they are not implemented capabilities.

**September 13 pause checkpoint:** use the [sprint status and restart backlog](sprint-status.md)
for the current order and completion evidence. The older candidate inventory
below is retained as design history. Do not treat it as autonomous authorization
to continue while the goal is paused.

**September 13 priority update:** the [brain-first shortlist](research/brain-first-shortlist.md) supersedes the starting sequence below. The immediate target is an inspectable whole retained-MaleCNS neural baseline. Body perturbation, sensory targets, and reduced circuits remain optional supporting experiments; they do not need to be completed before brain work.

The current [branch map](research-branches.md) documents three directions: grounded biomimetic control (active), transfer to software tools (later), and an exploratory alien-scientist/space-chemist direction (later). The active [controller research protocol](controller-research.md) begins with causal interventions on the inherited corrective mechanism, followed by a biologically grounded proprioceptive predictor and a testable active-inference candidate. This note retains the broader candidate inventory; it is not a required sequence of features.

## Direction: natural capability first

The user's central interest is biological realism in the mechanisms that produce capability, beyond a visually convincing fly or a repertoire of scripted movements. The current walking controller is supporting machinery. Its optimization makes experiments easier to interact with; it does not define the research goal.

Maintain a natural-capability branch that investigates neural dynamics, sensing, bodily feedback, adaptation, and their interactions. Keep a separate exploratory transfer branch for using a resulting controller in a software-agent environment. The long-range idea is a non-LLM system capable of working through a harness such as Ergod or a coding-agent harness. A third direction explores unfamiliar scientific hypotheses and novel engineering. These are research ambitions, not inferences from the connectome or established capabilities of this prototype.

The immediate planning task is to identify a biologically supported mechanism and an experiment in which its dynamics can succeed or fail. Avoid treating additional hand-authored drives or behavioral routines as evidence that natural capability has emerged.

The working architecture is an ongoing brain model inside a minimal sensory/action interface. Neural state evolves, inputs perturb it, outputs affect a body or environment, and consequences return as input. The adapter should expose and translate those interactions. Any intelligence supplied by the adapter itself must be counted separately. A coding-agent harness is not a prerequisite for this loop.

## What kind of model is this?

The current fly is an embodied dynamical model: a physical body changes over time, and a movement controller responds to inputs and feedback. Its body is a working simulation. Its controller uses coupled oscillators, correction rules, and recorded stepping templates. It is not an LLM, and it has not learned through this project.

An LLM is one kind of learned model. A small network that maps sensory inputs to movement can also be a learned model, without any language capability. The physics simulation supplies the environment in which that network can act and be evaluated. It is not itself an untrained neural network.

The connectome would supply another kind of structure: measured connections between neurons. To turn that structure into a functioning controller, we still need neuron dynamics, an interpretation of connection strengths, sensory inputs, motor outputs, and an explicit learning rule if weights are to change. The existing stepping controller already supplies useful movement priors, so this body-and-controller combination is not a blank slate.

## What embodiment establishes here

The user's concern is that a human-designed controller may supply the coordination that makes the fly look capable. That is a real limitation of this baseline. The recorded gait and hand-authored correction rules supply much of the motor behavior; a future policy that only chooses left/right drive inherits that competence.

There is still a physical feedback loop: position actuators pursue joint targets, contact and gravity affect the resulting movement, and the controller reads body feedback. Embodiment describes this coupling. It does not establish biological fidelity, learned coordination, or cognition. The current runtime produces joint targets from stepping templates rather than solving a new inverse-kinematics problem for every step. No flight task is implemented here.

For studying learning through the body, a useful proposed experiment is a small mechanical perturbation: a push or a change in ground friction. First measure the fixed controller's recovery. Then train a residual controller that can make bounded adjustments to the gait, using body observations rather than knowing the future perturbation. Compare recovery, falls, and control effort on perturbations excluded from training. A scripted correction and the unchanged controller are useful baselines.

Later, expand the learned controller's authority over joint targets or actuator forces. Record exactly which part remains hand-designed. Learning to choose a movement, learning to correct a movement, and learning the movement itself are different achievements. A residual policy tests the middle one; it does not establish that walking emerged from scratch.

## The loop we can build

```mermaid
flowchart LR
    W[World and target] --> S[Sensory observations]
    S --> C[Behavior controller]
    C --> M[Movement controller]
    M --> B[Physical fly]
    B --> W
    E[You or an Ergod agent] -. set up a trial .-> W
    B -. results .-> E
```

The behavior controller is the component we can exchange. The existing two-value left/right drive interface gives it a small action space while the movement controller continues coordinating the legs. This division follows the current [FlyGym turning-controller interface](https://neuromechfly.org/tutorials/4d_turning_controller/).

An Ergod agent could place a target, select a controller, start a trial, and inspect the result. Those are occasional decisions. The simulation should continue between them. This is a proposed interface; no Ergod connection exists in this project yet.

## Available experimental steps

This table describes reusable pieces, not a commitment to complete a target-seeking curriculum before beginning brain work. The user's later clarification prioritizes the natural-capability branch above.

| Step | What you can experience | What we would establish |
| --- | --- | --- |
| Responsive body | Steer, pause, and reset with movement close to wall-clock time | Measured simulation speed and frame delivery, with any fidelity changes recorded |
| A target the fly can sense | Place a target and watch the fly turn toward it | A complete observation-to-action feedback loop |
| A controller that learns | Train a small non-language network for target seeking or bounded gait correction | Improvement that persists on target placements or physical perturbations excluded from training |
| Connectome experiment | Run the same task using a documented neural circuit from MaleCNS | Whether that circuit's structure contributes relative to matched alternatives |

For a later visible interactive feature, a sensory target remains an option: a clearly labeled synthetic odor gradient sampled at two antenna positions. This is an inexpensive controllable signal, not a claim that we have reproduced the fly's olfactory system. A simple steering rule would establish a baseline before adding training. Keep the same body, sensing interface, target placements, and trial limits when comparing controllers. The active controller branch instead starts with the [bodily perturbation and feedback protocol](controller-research.md).

Record success rate, time to the target, path length, and falls across a small predetermined set of starting poses and target positions. A target behind the fly, a moved target, and an absent target help distinguish feedback from a memorized trajectory. Save controller version, seed, environment settings, and observations with each result.

## Two meanings of a blank slate

For an engineering experiment, start a compact trainable controller with random parameters while retaining the working body and locomotion controller. It learns how to use the available movements. It does not need to rediscover leg coordination to learn target seeking.

For a biomimicry experiment, keep a selected measured wiring pattern and investigate its dynamics or plasticity. That gives the model a biological structural prior. Compare it with a similarly sized shuffled network and a trained conventional controller under the same observation and action limits. Task success alone would not establish that the biological wiring caused the success.

The first connectome decision should be the specific sensory-to-motor pathway and a documented mapping into our body controller. MaleCNS provides annotations, connectivity, and neurotransmitter predictions, with [programmatic access and bulk data under CC BY](https://male-cns.janelia.org/download/). Its wiring does not directly provide every required physiological parameter. The current NeuroMechFly body and the male neural dataset also have distinct provenance; any combined model should record that choice.

## A candidate with biological evidence

The fly's internal heading system is a useful candidate to investigate because it has both circuit research and a link to action. [Kim and colleagues' ring-attractor study](https://research.janelia.org/jayaraman/KimRouaultScience2017_Downloads/) provides source data and simulation references. [Westeinde and colleagues, 2024](https://www.nature.com/articles/s41586-024-07039-2), combine recordings and interventions to examine how head-direction and goal-related signals produce steering through PFL populations. This is evidence for specific biological computations, not for a generally capable synthetic agent.

A proposed first experiment is to track an internal neural heading representation as a visual landmark moves, disappears, or conflicts with movement feedback. The model must maintain and update its own representation; copying the simulator's true angle into a display would not test that mechanism. Record angular error and drift, then perturb recurrent connections and sensory feedback separately. A direct angle tracker and a matched shuffled network supply informative controls.

This candidate still concerns orientation, but the object of study is persistent internal state and sensory integration rather than a new turning animation. A successful circuit could later participate in more complex environments or bodily control. It does not automatically bring motivation, associative learning, or flight. Its fit to MaleCNS cell types, selected equations, exact dataset, and source-code licensing still need review before implementation.

For learning specifically, the mushroom body is another candidate to evaluate. [Li and colleagues' connectome study](https://www.janelia.org/publication/the-connectome-of-the-adult-mushroom-body-provides-insights-into-function) identifies sensory inputs, output pathways, dopaminergic modulation, and links with the central complex. A proposed test would pair a sensory cue with an outcome, then test retained and reversed associations while disabling plasticity in a matched control. The plasticity rule and sensory mapping would require physiological justification rather than being inferred from connectivity alone.

The broader brain-model lane also has relevant precedents: [Shiu and colleagues, 2024](https://www.nature.com/articles/s41586-024-07763-9) investigate feeding and grooming sensorimotor circuits with a connectome-based computational model. [FlyGM, a 2026 preprint revised in June](https://arxiv.org/html/2602.17997v3), reports connectome-structured graph controllers trained for walking, turning, and flight. FlyGM includes trained input/output projections and latent neural computations; its reported task performance is not a reproduction of every biological neuron mechanism. These are research references for the next audit, not installed or independently reproduced systems. Exact code, datasets, weights, biological assumptions, compute requirements, and commercial-use terms remain to be checked for any selected implementation.

## Transfer into an agent harness

The transferable interface would expose observations, persistent controller state, selected actions, and the consequences of those actions. A harness adapter could translate between this interface and a small set of software tools. Such an adapter supplies access, not the ability to understand language, write code, plan, or select useful tools.

Begin that branch with a bounded non-language task: inspect one of several changing resources, remember what was observed, and choose an action under a fixed budget. Compare the same trained system across a bodily environment and this abstract environment. Record which components are reused and which are retrained. Transfer would mean measured retained or more efficiently acquired competence, rather than merely presenting the same model behind two interfaces.

The first software environment should be a local sandbox with explicit action choices. Broad filesystem or shell access would add no evidence of competence. Connecting to an existing commercial agent product remains later integration work; no such adapter is implemented here.

## Connections to the earlier biomimicry inquiry

A bounded review of the local `biomimicry` project found the user's "same object" inquiry in `VISION.md`, `FINDINGS.md`, and the gap notes. The project includes corrections and overturned claims. The following are possible experimental transfers, not established mechanisms in this fly.

| Source in the biomimicry project | What can transfer | What would distinguish a useful result |
| --- | --- | --- |
| `FINDINGS.md`, passive dynamic walking / morphological computation | An analogy: physical dynamics can reduce the intervention required from a controller | Vary damping/compliance and control gain under matched perturbations; measure effort, recovery, and failures |
| `vault/gaps/G19-safety-factor-derived-twice.md` | A load-versus-capacity accounting framework; adaptive redistribution is an additional hypothesis | Limit selected actuators, predict failure from the load/capacity model, then test whether feedback redistributes effort effectively |
| `vault/gaps/G22-scale-transfer-triage.md` | A proposed transfer criterion based on matching dimensionless dynamics | Derive relevant dimensionless groups, then compare jointly scaled conditions with one-variable controls |
| `vault/gaps/G28-marginal-value-gittins.md` | Resource-allocation mathematics under specified assumptions | Compare policies with travel cost, depletion, uncertainty, and revisitable resources; report when the stated assumptions break |

The first connection is the closest fit to the user's interest in bodily control: test what the body contributes while studying a neural controller's changing workload. The resource-allocation connection may become useful in the later harness branch, but it does not establish that a fly brain implements an index policy. The overturned G20 resize-versus-throttle claim is not used as support.

This preserves the earlier project's exploratory range while requiring an explicit mapping of variables, assumptions, and a result that could disconfirm each transfer. No files in the biomimicry project were changed.

## Keeping the future social experience practical

A useful first social feature would be a shared trial: one simulation, several viewers, and explicit control ownership. Each viewer should receive the same authoritative state. Pause inactive rooms and avoid running training in a latency-sensitive interaction loop. Model inference, training, physics, rendering, and browser delivery need separate budgets.

The local AMD machine's adjustable shared memory and the future Ergod host's approximately 8 GB VRAM budget remain distinct constraints. A small policy may be inexpensive to run, but we have not measured its cost yet. Training can require many more environment steps than watching a single fly.

FlyGym also has an [official MuJoCo WebAssembly browser game](https://neuromechfly.org/outreach/). That makes browser execution a concrete later candidate, especially for a personal experience. It would still need separate evaluation for shared state, devices, and Activity embedding; it is not automatically a multiplayer backend.

Current implementation and measured limits are recorded in [runtime evidence](runtime-evidence.md). This sequence keeps the personal fly experiment useful at each step while leaving Activity/dashboard integration as an optional later layer.
