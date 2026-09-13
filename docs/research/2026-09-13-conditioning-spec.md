# Conditioning experiment: source-led specification

**Scope.** This specifies a bounded, synthetic component-conditioning probe in
the fixed MaleCNS LIF graph. It is not olfactory conditioning, natural memory,
navigation, or an autonomous action learner. A direct-current cue and a direct
PPL101 teaching current are declared interventions. No cue identifier, reward,
goal, body state, or action enters the update rule.

## Primary biological constraints

[Hige et al. (2015)](https://doi.org/10.1016/j.neuron.2015.11.003) made in-vivo
whole-cell recordings from MBON-γ1pedc while pairing an odor with optogenetic
activation of PPL1-γ1pedc. It provides the closest experimental constraint for
this candidate, with several limits that must remain visible.

| Finding in the paper | Constraint on this probe | What it does **not** supply |
| --- | --- | --- |
| Pairing a 1-s odor with PPL1-γ1pedc activation produced a large, odor-specific, long-lasting reduction in the MBON response. The paper reports suppression through recordings lasting at least 40 minutes. | Evaluate trained and untrained cue responses separately and preserve learned weights across the explicitly declared retention interval. | A conversion from wall-clock biological minutes to the native simulator clock, or a required magnitude of weight change. |
| The forward protocol began DAN light pulses 0.2 s after CS onset. A backward protocol placed odor onset 0.5 s after the final pulses and found no response change. | A primary forward condition needs preceding/recent cue activity at the teacher spike; a backward condition with matched nominal interventions must be included. | An eligibility time constant. The proposed 500 ms trace is an engineering parameter, not a fit to this experiment. |
| Odor-evoked MBON-γ1pedc EPSC charge decreased about 90% and spike count about 80% after the paper's pairing; the control odor was much less affected. | Record cue-evoked MBON11 spikes and changed edge efficacies as distinct outputs. Directional depression of the trained cue relative to control is the qualitative target. | A reason to fit this model's current, spike rate, efficacy floor, or learning rate to those measurements. Native LIF spikes and edge weights are not patch-clamp pA or a direct physiological reproduction. |
| LTD persisted when MBON spiking was blocked, while KC excitability and cue representation did not show a CS+-specific change. | A presynaptic-KC eligibility signal plus dopamine gate, without a postsynaptic-spike requirement, is qualitatively consistent with the result. | Direct evidence for an exact eligibility variable, its decay, or a multiplicative update equation. |
| Sparse KC odor ensembles overlapped only partly; overlap predicted interference/generalization across odors. | Log cue-specific presynaptic spike sets and their overlap before training. Test a novel cue with predeclared low versus higher overlap. | A license to name arbitrary direct-current patterns “odors,” or an expectation of specificity when the synthetic populations overlap. |

The paper's central evidence is compartmental: PPL1-γ1pedc and
MBON-γ1pedc overlap in γ1/peduncle, and dopamine action differs across mushroom
body compartments. It is not evidence that every KC-to-MBON edge labeled by a
whole-connectome annotation has the same receptor location, dopamine exposure,
or plasticity rule.

## Retained anatomy and the candidate mask

The current MaleCNS structural inspection identifies these source IDs:

| Candidate role | Left | Right | Status |
| --- | ---: | ---: | --- |
| MBON11 | 10,704 | 11,402 | Retained graph node and annotation. The label/instance supports a γ1pedc-related candidate, not a physiological identity check. |
| PPL101 | 11,900 | 11,327 | Retained graph node and annotation. Direct current is an engineered teaching intervention, not measured dopamine release. |

The proposed plastic set is existing, declared positive-weight
`KCg* → MBON11` graph edges only. Its membership must be stored as source IDs,
graph indices, edge indices, mask hash, and baseline weight hash for each run.
The whole graph otherwise keeps its native dynamics and fixed edges.

This is a **γ-lobe-component approximation**, not a resolved γ1pedc synaptic
compartment. Hige et al. considered MBON-γ1pedc potentially connected to both
α/β and γ KCs, and the detailed compartment anatomy includes γ-lobe and
peduncular regions. The MaleCNS edge list has cell types and adjacency but not
the required pre/post-site locations or receptor localization. Selecting only
`KCg*` limits the known α/β/peduncle confound and makes the manipulated
population inspectable. It also deliberately omits possible α/β contributions.
Selecting all KC afferents would not be a more faithful default: it would pool
those unresolved peduncular inputs. Treat an all-KC mask, if ever evaluated, as
a separately predeclared structural-sensitivity condition, never as a resolved
compartment control.

The link from the paper's PPL1-γ1pedc / MBON-γ1pedc preparation to MaleCNS
`PPL101` / `MBON11` labels is therefore structural inference across datasets,
not a measured one-to-one physiological correspondence. The exact local
inspection is [candidate.json](../../outputs/learning-circuit-inspection/20260913T084444694667Z/candidate.json).

## Candidate rule and non-negotiable accounting

For each selected presynaptic KC edge, maintain a trace driven only by observed
native KC spikes:

```text
on KCg spike i:       e_i <- e_i * exp(-Δt / 500 ms) + 1
on PPL101 spike d:    w_i,j <- declared_depression(w_i,j, e_i, d)
```

The depression is multiplicative only on the declared, existing `KCg* →
MBON11` edges. The updater must use observed PPL101 spikes, rather than a
teacher-current flag; a current that fails to evoke a PPL101 spike changes no
weight. The 500 ms trace, its amplitude, efficacy floor, and learning rate are
engineering choices to freeze before the primary comparison. They must not be
tuned against the expected direction, source spike counts, or downstream body
output. If a later trace-constant study is wanted, predeclare a calibration set
and reserve separate, untouched cue/timing trials for evaluation.

The primary rule must also declare which PPL101 cell gates which MBON11 target.
Hige et al. activated one identified PPL1-γ1pedc neuron while recording its
compartmental MBON. Same-side PPL101-to-MBON11 gating is therefore the clearer
component approximation. Pooling both PPL101 spike streams across every
bilateral selected edge is a different, bilateral synthetic-teacher condition,
not an implicit consequence of the anatomy. Reconstructed PPL101→MBON11
contact fractions are not measured dopamine release, receptor occupancy, or a
calibrated gate gain.

The experiment record needs all of the following:

- Exact direct-current vectors, start/end times, native input hashes, and the
  selected KC/PPL101/MBON11 IDs. A direct-current pattern is a synthetic cue;
  PPL101 current is synthetic teacher stimulation.
- Observed KC and PPL101 spike times, trace values at each update, changed edge
  count, per-edge efficacy delta, and pre/post weight hashes.
- Cue-evoked MBON11 spikes before and after training, reported separately from
  the edge statistics. No forced MBON output, body action, or decoder score is
  a conditioning result.
- Explicit reset policy for membrane/queue state, traces, random seed, and
  weights. Dynamic-state persistence and plastic-state persistence are separate
  variables.

## Frozen primary comparison

Use fresh native state, the same fixed graph, and predeclared synthetic cue
vectors. The teacher current is delivered only by the schedule; it never
selects an action or directly writes a weight.

| Condition | Required comparison | Failure boundary |
| --- | --- | --- |
| Forward paired | Cue is active before/recent to observed PPL101 spikes; learning enabled. | A changed MBON response is an effect of this component protocol, not an odor memory or behavioural preference. |
| Frozen plasticity | Same cue and teacher currents, seeds, timing, and state protocol; updates disabled. | Differences in PPL/KC spiking invalidate a clean update-only comparison and must be shown. |
| Unpaired | Same declared cue and teacher interventions, but a predeclared separation outside the forward window. | It must retain full input/spike logs; matching scheduled current is not matching observed spikes. |
| Backward | Teacher stimulation precedes cue, following the paper's order logic. | A no-effect result is required for the model's timing claim, but not proof of the paper's biochemical mechanism. |
| Trace reset | Clear eligibility traces after the cue and before teacher delivery, while recording the altered state rule. | This tests trace dependence, not a biological erasure procedure. |
| Weight reset | Restore the frozen original selected-edge weights before test, with fresh dynamic state. | It tests whether any effect depends on persisted weights; it does not test natural forgetting. |
| Novel cue | A predeclared untrained cue with recorded KC-set overlap to the trained cue. | Similar response is only generalization evidence if overlap and all other inputs are reported. |

Keep the forward-versus-backward, paired-versus-unpaired, and plastic-versus-
frozen contrasts primary. Run them before any selection of a rule parameter or
decoder. A retention test should measure the same trained and control cue after
a predeclared interval with no additional teacher current. If that interval is
shorter than the paper's 40-minute recording span, call it only model-state
persistence, not biological retention.

## Decisions this probe can and cannot support

The probe can show whether this fixed-engine, structurally inferred mask, and
declared synthetic intervention produce a timing-dependent, cue-selective
change that requires eligible KC spikes, observed PPL101 spikes, and persisted
selected weights. It can also falsify that narrow mechanism if the controls
fail or if untrained/trace-reset/frozen conditions change equally.

It cannot establish that MaleCNS reproduces an odor, shock, dopamine release,
compartment-local receptor biology, natural aversive memory, learned navigation,
or a general autonomous learning system. The body and action adapter remain
outside this primary experiment. Any later behaviour test must add a separate
sensor/action ledger and preserve these neural controls.

## Sources

- [Hige, Aso, Modi, Rubin & Turner (2015), *Heterosynaptic plasticity underlies aversive olfactory learning in Drosophila*](https://pmc.ncbi.nlm.nih.gov/articles/PMC4674068/), Neuron 88, 985–998. Primary physiology, timing, cue specificity, and compartment constraints.
- [Aso et al. (2014), *The neuronal architecture of the mushroom body provides a logic for associative learning*](https://elifesciences.org/articles/04577). Compartment/peduncle anatomy needed to limit the mask claim.
- [Current learning-memory lead ledger](learning-memory-leads.md). Project-level boundary between dynamic, plastic, and external state.
