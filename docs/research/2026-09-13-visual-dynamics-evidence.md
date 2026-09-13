# Visual dynamics evidence for the next MaleCNS revision

**Scope.** This is a source-led assessment of the pinned native MaleCNS runtime,
not a recommendation to change its default. It separates retained anatomy from
model dynamics and from external sensory encoding. The immediate problem is that
dark retinal luminance still yields a biased fixed-BCI turn, while the
natural-role DNa02/DNp09/MDN/MN9 comparator is quiet in the current studies.
Those are observations of this model and adapter, not measurements of a fly.

## What the pinned runtime actually does

The native engine uses every retained graph edge, static transmitter-derived
signs, and one uniform LIF scheme with a single-exponential synaptic conductance
state: an arriving spike increments `g`, then `g` decays with a 5 ms time
constant. This is not a literal alpha-function impulse response. Its
membrane/rest/reset/threshold values are -52/-52/-45 mV; membrane decay is 20
ms; delay is 1.8 ms; refractory time is 2.2 ms; integration is 0.1 ms. The
conductance equation and most constants follow the framework reported by
[Shiu et al. (2024)](https://doi.org/10.1038/s41586-024-07763-9), while the
unitary synaptic scale is a fitted free parameter in that work.

The present graph is nonetheless **MaleCNS v1.0**, not Shiu et al.'s female
FlyWire central-brain model. The pinned builder maps retained MaleCNS R1–R6
cells to inferred UV coordinates through their contacts onto L1/L2/L3 and keeps
L1/L2/L3/L5 as graph nodes. The official
[MaleCNS release](https://male-cns.janelia.org/download/) is the anatomy and
annotation source; it does not supply receptor kinetics, calibrated retinal
angles, membrane parameters, or an action decoder. A parameter or validation
result from the female model cannot silently be treated as a MaleCNS result.

At the sensory boundary, however, the pinned
[`doom/engine.py`](../../.runtime/brain/source/doom/engine.py) and
[`doom/native.py`](../../.runtime/brain/source/doom/native.py) apply three
additional choices:

| Current choice | What is supported | What remains a model choice |
| --- | --- | --- |
| 10 ms discrete low-pass applied once per supplied frame | Photoreceptors and early visual neurons have temporal dynamics. | This time constant, discrete update rule, and its coupling to a 5 ms input call are not calibrated to this preparation. |
| `drive[R1–R6] = 30 × L / (0.02 + L)` | Light increases outer-photoreceptor activity; the input is bounded. | Both constants, the saturating shape, units, and conversion of a graded receptor signal into a direct LIF drive are local assumptions. The source itself labels this as uncalibrated. |
| `drive[L1,L2,L3,L5] = 12` | R1–R6 are histaminergic and light drives inhibitory histamine-gated responses in lamina targets. | A uniform positive, always-on 12-unit current to four types is neither a measured basal current nor a receptor model. It is a computational workaround for a zero-baseline, spiking LIF network. |

The sign rationale is biologically plausible but incomplete. In Drosophila,
outer photoreceptors release histamine; lamina monopolar cells show graded
hyperpolarizing light responses through histamine-gated chloride receptors.
[Gengs et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC6670387/) provide direct
receptor and physiology evidence. It supports the expected *direction* of the
R1–R6-to-lamina effect. It does not supply the current runtime's tonic drive,
its saturating input equation, its uniform LIF conversion, or a population-wide
parameterization for L1/L2/L3/L5.

This distinction matters because the Shiu paper explicitly treats all neurons
as identical spiking units, omits receptor dynamics and non-spiking neurons,
and states that absolute firing rates are unlikely to be accurate. Its validated
sensorimotor experiments concern selected peripheral stimulation in a female
central-brain model; they do not validate visual transduction, a tonic lamina
current, or a MaleCNS-to-FlyGym decoder.

## The visual pathway already in the graph

Do not stack a second optic lobe on top of the retained graph. The current
MaleCNS graph already contains the R1–R6 inputs, lamina nodes, medulla/lobula
pathways, and T4/T5-labelled cells. Adding a full Reichardt, T4/T5, or FlyVis
optic-lobe network in parallel would make any later response ambiguous: a
signal could have come from the imported model rather than the retained graph.

There is strong biological structure to use as a benchmark instead. In
[Maisak et al. (2013)](https://www.nature.com/articles/nature12320), T4 and T5
subtypes were directionally tuned to four cardinal directions, with T4 selective
for ON edges and T5 for OFF edges; blocking their output selectively impaired
corresponding lobula-plate and walking-turn responses. These are response and
causal targets for the existing graph's named populations. They are not a
license to assign an unmeasured T4/T5 firing-rate curve to MaleCNS cells.

The task-optimized
[Lappalainen et al. (2024)](https://doi.org/10.1038/s41586-024-07939-3) model
and its official [FlyVis implementation](https://github.com/TuragaLab/flyvis)
are useful comparison instruments, not a drop-in replacement. FlyVis constrains
architecture with connectomics **and optimizes free dynamics/parameters for
optic-flow estimation**. Its published ON/OFF and T4/T5 response properties are
predictions of that task-trained model. It is reasonable to infer that task
optimization contributes to those predictions, but the paper does not make them
direct supervised training targets. Use its stimulus suite, response summaries,
and ablation logic as external references; do not import its learned optic-lobe
weights or duplicate its layers inside MaleCNS. Its data/model lineage must also
remain separate from the MaleCNS individual and annotation namespace.

## Best next revision: calibrate the boundary, then test endogenous paths

The strongest next revision is an **input-only, versioned visual-boundary
model**. It should continue to drive the existing MaleCNS R1–R6 nodes and leave
all graph edges, L1/L2/L3/L5, T4/T5, and downstream anatomy untouched. It should not
add a synthetic motion circuit or alter the fixed BCI while sensory dynamics are
being identified.

1. Predeclare a small family of R1–R6 drive transforms with a separately
   switchable lamina-baseline hypothesis. Treat `lamina_bias=12` as one
   condition, not as biological ground truth.
2. Predeclare a calibration stimulus set for dark baseline, ON and OFF step
   polarity, contrast-response shape, adaptation to repeated flashes, and
   temporal-frequency response. Select within the declared family only with
   that set; reserve a separate, untouched evaluation set before selection.
   Keep a no-extra-lamina condition and report full drive/state traces, not
   only decoder output.
3. Evaluate the selected boundary on reserved motion stimuli. For the retained
   T4/T5-labelled cells, report ON/OFF segregation, preferred-versus-null
   direction contrast, direction tuning, latency, and response under contrast
   reversal. Require comparison with shuffled spatial input and a matched
   temporal-spectrum control.
4. Only after those measurements are frozen, examine whether declared
   descending readouts or the engineered FlyGym adapter change. Report the
   adapter contribution separately from neural sensitivity.

This approach can falsify both convenient stories. If removing or calibrating
the tonic lamina hypothesis eliminates the fixed-BCI dark bias but also destroys
all reserved visual discrimination, it is not a solved visual pathway. If
T4/T5 benchmarks fail while the fixed decoder moves the body, that result cannot
validate the proposed retained-graph visual route. The failure could arise in
the sensory boundary, uniform dynamics, cell-label mapping, or downstream
readout; body motion alone cannot distinguish them. If T4/T5 benchmarks improve
but natural-role descending comparators remain quiet, downstream readout/body
mapping becomes a specific remaining hypothesis, not a settled diagnosis.

## Discriminating measurements before any default change

| Question | Required paired measurement | Interpretation boundary |
| --- | --- | --- |
| Is dark activity caused by tonic lamina current? | Same fresh-state dark trial at 0 and 12, plus a predeclared intermediate sweep; record lamina, T4/T5, selected readouts, and decoder. | A change localizes sensitivity to the imposed current, not to a biological resting rate. |
| Does the input transform have useful temporal structure? | Matched-energy ON/OFF steps, flashes, contrast ramps, and repeated flashes; preserve per-R1–R6 input hashes and internal drive summaries. | Passing an artificial input test does not calibrate optics or phototransduction. |
| Does the retained graph compute visual motion? | Reserved moving ON and OFF edges in preferred/null directions, with spatial shuffle and temporal-spectrum controls; measure existing T4/T5 groups before any BCI. | T4/T5 labels and connectomic membership do not prove functional identity in this LIF model. |
| Is body turning neural rather than a controller default? | Replay the exact sensory/neural sequence with normal and zero applied motor output, then compare to a fixed/adapted readout. | The body adapter is engineered; a paired effect is not a natural motor-command claim. |

The present background condition also needs precise language: zero *retinal
luminance* is not zero neural drive when `lamina_bias=12`. Conversely,
`lamina_bias=0` is a model ablation, not automatically a realistic dark state.

## Documentation check

The current live-runtime documentation describes a reversible MaleCNS-to-
engineered-gait connection, while keeping its motor mapping explicit. Root
corrected the earlier stale scope wording during this review. This note does not
identify an outstanding current claim that there is no brain-to-body link. None
of that documentation validates a natural fly brain-to-muscle mapping.

## Sources and scope boundaries

- [Shiu et al., *A Drosophila computational brain model reveals sensorimotor processing*](https://doi.org/10.1038/s41586-024-07763-9): source for the comparable whole-brain LIF framework and its stated limits; female FlyWire central brain, not the present MaleCNS runtime.
- [Shiu model code](https://github.com/philshiu/Drosophila_brain_model): official reproducibility code for that paper; not evidence for this visual encoder.
- [Gengs et al., *Distinct Roles for Two Histamine Receptors*](https://pmc.ncbi.nlm.nih.gov/articles/PMC6670387/): histaminergic photoreceptor-to-lamina sign and graded lamina physiology.
- [Maisak et al., *A directional tuning map of Drosophila elementary motion detectors*](https://www.nature.com/articles/nature12320): T4/T5 ON/OFF, directional, and behavioural benchmark targets.
- [Lappalainen et al.](https://doi.org/10.1038/s41586-024-07939-3) and [FlyVis](https://github.com/TuragaLab/flyvis): task-trained connectome-constrained visual model; use as a comparator, not as embedded evidence of MaleCNS dynamics.
