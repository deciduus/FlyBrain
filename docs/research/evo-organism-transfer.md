# EvoOrganismMod transfer audit

September 13, 2026. This is a static audit of the locally supplied private
snapshot, pinned to
[`99159eef60a69d00c3c42ac7fcb85c826d66b0bc`](https://github.com/deciduus/EvoOrganismMod/tree/99159eef60a69d00c3c42ac7fcb85c826d66b0bc).
It is not an execution result, a validation of README claims, or evidence that
the code implements a biological nervous system. This focused source review
covers `core-creature.py`, `systems-neural.py`, `systems-learning.py`,
`systems-movement.py`, and `utils-save_load.py`. README and repository-tree
descriptions are treated only as claims; the environment and tests were not
downloaded or executed.

## What actually selects action

The observed update path is:

    Creature.update
      -> fixed state transitions and nearby-entity memory writes
      -> LearningSystem.update / apply_learned_patterns
      -> fixed movement-state transition
      -> MovementSystem.update_movement / calculate_movement
      -> state-specific velocity rule and movement physics

`Creature.update` explicitly switches states such as `fleeing` and
`seeking_resource`, then calls the learning and movement systems in that order
([creature.py#L498-L628](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/core/creature.py#L498-L628)).
`calculate_movement` dispatches directly on named game states such as
attacking, fleeing, resource seeking, and wandering
([movement.py#L25-L79](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/movement.py#L25-L79));
the update then integrates that velocity, collision response, stamina effects,
drag, a random nudge, and world bounds
([movement.py#L1278-L1462](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/movement.py#L1278-L1462)).

The supplied files define a neural-network `forward` method with an attention
and short memory vector ([neural.py#L87-L126](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/neural.py#L87-L126)),
but the static call search over this supplied snapshot found no invocation of
that method. It therefore does not establish a neural policy on the observed
action path.

## Separation of rules and mutable state

| Category | What the snapshot supports | Transfer judgment |
| --- | --- | --- |
| Fixed semantics | Named game states, hunger and resource gates, combat/flee probabilities, hand-set resource/social/threat meanings, state-specific velocity calculations, and physics constants. The learning vector is a fixed set of combat/resource fields ([learning.py#L170-L231](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/learning.py#L170-L231)). | Do not carry the creature, combat, food, social, or trait ontology into a fly model. Those are design rules, not discovered representations. |
| Mutable experience | Nearby entities update a quantized spatial table and episodic records ([learning.py#L305-L407](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/learning.py#L305-L407)). Learned-pattern application can alter a few game attributes, but it does not choose a motor direction or invoke the neural network ([learning.py#L519-L655](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/learning.py#L519-L655)). | Reuse the architectural idea of separately logged, queryable experience. Define any state from fly observations and task adapters, with provenance and a declared read/write policy. |
| Neural state | The network owns recent-pattern buffers, a consolidated memory vector, weights, biases, and attention weights ([neural.py#L6-L85](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/neural.py#L6-L85)). | Potentially useful as a bounded internal-state interface, but not as evidence for neural learning or memory until connected to declared sensory input, action readout, and an outcome-based update. |
| Evolution | Reproduction averages and mutates only weight matrices ([creature.py#L1421-L1473](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/core/creature.py#L1421-L1473)); the getter/setter omit biases, attention weights, and memory ([neural.py#L128-L167](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/neural.py#L128-L167)). | A later population experiment can use versioned inherited parameters and held-out evaluation. It should not be called evolution of a fly-like controller unless the inherited state, mutation, selection, seeds, and fitness are all recorded. |

One connection is particularly uncertain: a resource interaction calls
`learn` with keyword arguments ([creature.py#L1177-L1200](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/core/creature.py#L1177-L1200)), while the supplied method takes one `experience` object
([learning.py#L138-L168](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/systems/learning.py#L138-L168)).
Static evidence therefore does not support treating that interaction as a
working reward-learning route.

## Transferable design ideas, rebuilt for a fly-brain project

1. **Persistence:** retain an explicit episode/state record with schema version,
   circuit version, parameter hashes, inputs, actions, outcomes, and reset
   boundaries. The supplied serializer excludes networks, learning, and
   movement systems before reinitializing them
   ([creature.py#L2020-L2074](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/core/creature.py#L2020-L2074)).
   Its pickle loader and unimplemented restoration helpers
   ([save_load.py#L39-L165](https://github.com/deciduus/EvoOrganismMod/blob/99159eef60a69d00c3c42ac7fcb85c826d66b0bc/utils/save_load.py#L39-L165))
   are not a model to reuse. Use explicit safe data formats and migrations.
2. **Embodiment:** keep a declared sensory-to-circuit-to-descending-to-body
   interface, plus feedback from the physical body. Let FlyGym remain a
   measurable body adapter while a whole connectome neural engine is introduced
   above an explicitly engineered downstream gait controller.
3. **Memory:** keep short-lived circuit state separate from episodic records
   and long-term derived summaries. Each state change needs a source, update
   rule, and ablation, rather than semantic labels such as food or threat.
4. **Evolution:** treat inheritance and selection as an optional research
   layer over frozen, reproducible controller versions. Compare descendants on
   both fly-relevant validation and declared novel tasks; separately measure
   all information or capability supplied by the task adapter.

## Boundary for current work

EvoOrganismMod is useful as a cautionary architecture reference: persistence,
embodiment, mutable state, and population experiments need explicit interfaces
and evidence. It is not a source of fly behavioral categories, a substitute
for a connectome, or evidence that a network can be said to control the body.
The active target remains a real fly-brain-constrained controller whose
biological assumptions, adapter contribution, and novel-task results can each
be tested independently.
