# Learning and memory leads around the fly brain

**Date:** 2026-09-13. These are five biologically anchored leads for extending a measured fly-brain/body apparatus. They are ranked for evidence and reuse potential, not for claims of whole-brain realism. Natural behavior is a validation anchor; the same mechanisms may support useful non-natural tasks if the interface and objective are stated.

Memory needs three separate ledgers. A **dynamic state** is activity carried across timesteps and erased by reset, such as a heading bump or recurrent neural state. A **plastic state** is a parameter changed by experience, such as a dopamine-gated synaptic weight, and should persist across trials only when the experiment explicitly preserves it. An **external episode log or checkpoint** is storage outside the model; recording a trajectory does not give the fly internal memory. Random initial states or random controls are useful robustness probes, but random connectivity is not required for a biomimetic model whose anatomical graph is fixed.

## 1. Mushroom-body compartmental architecture as the biological specification

[Aso et al. (eLife, 2014)](https://elifesciences.org/articles/4577) mapped the adult mushroom body as an associative circuit: roughly 2,000 Kenyon cells, 21 MB output-neuron types, 20 dopaminergic-neuron types, and 15 compartments. The key preserved idea is compartment-specific convergence of dopamine onto Kenyon-cell to MBON synapses, giving sensory cues a learned valence. This is anatomical and functional evidence, not a complete dynamical model.

There is no maintained runnable simulator or pretrained weight set attached to this paper that should be treated as the implementation. Reuse the neuron classes, compartment boundaries, and candidate sensory/teaching interfaces as a provenance layer. Do not invent membrane dynamics or call a fixed MBON decoder “learning.” The paper is open access; check the article and any cell-atlas assets separately before redistribution. CPU/GPU needs are not specified. **Use:** biological design constraint and cell-type naming; **status:** adopt as specification, not code.

## 2. Central-complex heading state and path integration

[Seelig and Jayaraman (Nature, 2015)](https://www.nature.com/articles/nature14446) recorded ellipsoid-body population activity that tracks visual landmarks and self-motion, with orientation representation persisting when both cues are absent. [Green et al. (Nature, 2017)](https://www.nature.com/articles/nature22343) supplied a circuit architecture for shifting the heading estimate with angular velocity. Together these support a short-term heading state with visual anchoring and self-motion update. “Persistent activity” is evidence for a dynamic state; it is not long-term associative plasticity.

The papers do not provide a drop-in whole-circuit runtime. Reduced ring-attractor models exist, including the [Cope et al. PLOS One model](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0172325), but its implementation and parameters remain a research model rather than a FlyBrain dependency. No pretrained weights or GPU requirement is established. **Use:** a falsifiable transient-memory benchmark: cue, rotate, remove cue, measure drift and reset; **status:** adopt as a dynamics hypothesis, with the ring and sensory-to-bump mapping declared as engineered abstractions.

## 3. FlyVis as a bounded visual comparator

[Lappalainen et al. (Nature, 2024)](https://www.nature.com/articles/s41586-024-07939-3) and the [official MIT-licensed FlyVis repository](https://github.com/TuragaLab/flyvis) provide a runnable, connectome-constrained visual model with released pretrained artifacts. It preserves a measured optic-lobe graph and tests optic-flow response predictions, but remains a visual-motion model rather than a memory system or whole-brain engine. The learned parameters are model artifacts, not fly synapses; documentation does not establish an 8-GB-host performance bound.

Use FlyVis as a controlled visual comparator or a later replacement for a declared visual subgraph. It must not be inserted alongside MaleCNS optic lobes without specifying which graph, sensor transform, dynamics, and output interface are authoritative. The fuller interface, license, asset, and hardware audit is in [vision-control-leads.md](vision-control-leads.md).

## 4. Dopamine-gated reinforcement-prediction-error plasticity

[Bennett, Philippides, and Nowotny (2021)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8105414/) modelled mushroom-body Kenyon cells, MBONs, and dopamine signals using a reduced rate circuit. A prediction-error rule updates cue values and the model reproduces several conditioning and blocking observations. The biology preserved is the division between cue representation, outcome-related dopamine, MBON value, and KC→MBON plasticity. The reduction to two compartments, rate units, selected cue sparsity, and chosen update rule is engineered.

The authors provide [MATLAB code and source data](https://github.com/BrainsOnBoard/paper_RPEs_in_drosophila_mb). That repository is GPL-3; the included `.mat` and spreadsheet assets should be tracked separately from code. The README reports sub-second single-model runs on MATLAB/CPU but hours for some analyses and optional MATLAB parallel workers; no GPU requirement is documented. **Use:** the clearest small plasticity baseline: plasticity on/off, cue reversal, extinction, and reset-versus-persist tests; **status:** adopt for a controlled learning experiment after the sensory and body interfaces are explicit.

## 5. Heterogeneous dopamine signals and recurrent MB state

[Jiang and Litwin-Kumar (PLOS Computational Biology, 2021)](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1009205) used a recurrent model of the fly mushroom body to ask how heterogeneous dopamine-neuron signals can support tasks and generate testable hypotheses. The biological anchor is that dopamine cells are not a single scalar reward channel. The recurrent network, task optimization, and inferred signal diversity are model choices; this is not a measured full connectome or proof that optimized signals are what a fly computes.

The [research code repository](https://github.com/alitwinkumar/jiang_litwin-kumar_mb_rnn) is GPL-3, but its README is minimal and does not document a stable pretrained-weight or hardware distribution. Treat CPU/GPU cost as unknown until measured. **Use:** a comparator for heterogeneous teaching signals after a simpler MB rule works; **status:** reference/inspiration, with GPL compatibility and reproducibility checked before integration.

## Fit to the current apparatus

The body motor controller is a hand-coded CPG and contact-correction system. Its phases, magnitudes, retraction, stumbling, and persistence arrays are transient and reset to a seeded state; its correction vectors are fixed program parameters ([`controller.py`](../../flybrain/controller.py)). A separate whole-MaleCNS service now supplies neural activity and drives that gait through an explicit adapter, including physical-landmark sensory feedback. Its weights remain fixed and no learned memory is demonstrated. The extension boundary is body → declared sensory encoding → brain-state/plasticity module → declared neural readout → existing gait, with every state and reset rule logged. See the [current findings](../findings/README.md) and [organism goal](../organism-goal.md).

The immediate anchor should be the retained whole MaleCNS graph, with an explicit, versioned neural-dynamics choice and a measured resource profile. The public MaleCNS release is connectome data, not a ready-made whole-brain engine, so “whole-circuit baseline” means instantiating the retained graph with documented cell, synapse, neuromodulator, and sensory/action assumptions and reporting which pieces remain placeholders. Do not assume the graph is too costly before profiling it. A candidate compartment-specific plasticity layer can then be added to that baseline and tested against fixed-parameter and dynamic-state-only versions.

Reduced MB, central-complex, or other subgraphs remain useful controls and interpretable extensions; they are not prerequisites for the whole-graph anchor. Run cue pairing, reversal, extinction, and reset/persist splits while reporting behavior, weight changes, neural-state trajectories, graph coverage, and compute separately. Keep the FlyVis visual comparator on its own declared interface. A generic active-inference package such as pymdp remains a comparator, not a biological lead, because these five have stronger fly-specific evidence.

## Next conditioning candidate, after the persistence check

The user clarified that sensory/mechanical constraints should shape the
experience while the neural learner acquires useful relationships and choices.
The learning rule and its biological justification still need to be supplied;
the current fixed weights cannot learn simply because the environment is richer.

[Hige et al. (2015)](https://pubmed.ncbi.nlm.nih.gov/26637800/) provide a concrete
candidate: pairing odor with activation of identified dopamine neurons reduced
odor-evoked synaptic input to an identified mushroom-body output neuron. The
effect depended on temporal order and was compartment-specific. Sparse odor
representation overlap affected specificity and generalization. These are
useful constraints for a conditioning experiment, rather than a generic update
to every graph edge.

A fresh [local anatomical inspection](../../outputs/learning-circuit-inspection/20260913T084444694667Z/candidate.json)
identifies MaleCNS MBON11 source IDs 10704/11402 and PPL101 IDs 11900/11327,
with their source side and instance labels. It retains exact candidate KC
afferent edge indices and source hashes. The MBON11 cells have 2,048 and 2,136
candidate KC afferent edges respectively in this graph. Names and adjacency
alone do not establish compartment-resolved eligibility, physiological
equivalence to the paper, or appropriate stimulation strength.

Next establish the candidate circuit's response under explicitly synthetic
cue and teaching inputs, then define a compartment-justified plasticity rule.
Predeclare forward, backward/unpaired, frozen-plasticity and independent-cue
controls, followed by retention and changed-cue tests. Count any supplied
stimulation, readout or action mapping as part of the apparatus. A component
conditioning result can proceed while optics is calibrated, but must not be
reported as learned autonomous navigation.

The current [neural checkpoint](../findings/2026-09-13-neural-persistence.md)
restores dynamic state exactly and treats weights as fixed model identity.
Persisting learned parameters therefore needs its own format and validation,
with both the original anatomical weights and experienced changes retained.
