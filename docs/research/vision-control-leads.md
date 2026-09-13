# Vision and brain-to-body leads

September 13, 2026. This is a source-ranked design ledger for a biomimetic AI
built around actual fly-brain evidence. Natural fly behavior is a validation
reference. It does not limit later, deliberately novel tasks, provided the
task adapter, observation transform, action transform, and its contribution to
performance are measured separately. A generic agent connected to fly-shaped
inputs and outputs would not satisfy this direction.

The present local application is a FlyGym/MuJoCo walking-body baseline with a
procedural controller. It has no connectome, neural dynamics, visual circuit,
or learning loop. The neural, visual, and connectome extensions below are not
installed or running here.

**Execution follow-up:** after this source review, a separate full-MaleCNS
neural probe was installed and run. It uses synthetic retinal-population input;
none of the proposed calibrated vision or brain-to-body integrations below
was implemented. See [current runtime evidence](../brain-runtime-evidence.md).

## How these leads are ranked

1. Direct anatomical and physiological constraints rank ahead of an attractive
   demo or a general-purpose learning result.
2. A clean, declared interface ranks ahead of a claim that a model is already a
   whole animal. The needed interfaces are retina pixels to a visual circuit,
   visual/central state to descending populations, descending state to the VNC
   or body action representation, and feedback back into the model.
3. Code, connectome data, pretrained weights, and task assets have separate
   provenance. A repository license does not settle its data or checkpoints.
4. CPU/GPU statements below are source evidence, not a local compatibility or
   speed claim. “Not reported” means this review did not find a primary,
   reproducible hardware result.

## Vision: five leads

| Rank | Lead and type | Biological support | Runnable material and terms | Hardware evidence | Fit and missing piece |
| --- | --- | --- | --- | --- | --- |
| 1 | [FlyVis](https://github.com/TuragaLab/flyvis), with its [Nature paper](https://doi.org/10.1038/s41586-024-07939-3): connectome-constrained recurrent optic-lobe model and code | Its cell types, signs and connectivity derive from published optic-lobe measurements. The paper tests predicted responses against measured visual responses, including ON/OFF and T4/T5 direction-selectivity constraints. It is not a complete visual brain or a motor model. | Official PyTorch implementation, tutorials, released trained models and supplementary connectome/response data are described by the paper. The repository is MIT. Record the exact checkpoint and any bundled data terms before redistribution. | PyTorch implies CPU execution is possible in principle; the reviewed paper/repo is not evidence that an end-to-end embodied instance reaches a particular CPU or GPU rate here. | **Best first visual-circuit lead.** Feed a declared, resampled retina into it and expose a small declared output population. Missing: eye-to-FlyVis coordinate/calibration, temporal alignment, motor decoder, feedback, and held-out neural/behavioral tests. |
| 2 | [FlyGym / NeuroMechFly vision](https://github.com/NeLy-EPFL/flygym): embodied compound-eye tool | The project models ommatidia on a hexagonal lattice and reports simulated retinal input. This constrains the sensor geometry; it does not supply a connectome-derived optic-lobe computation. | Official FlyGym code is Apache-2.0. Model assets and any scenes should retain their own notices. It is a tool, not released neural weights or a visual policy. | The current main README reports approximately 2x CPU and 60x real-time GPU/Warp throughput for FlyGym 2.x in its own configurations. This repository has not measured visual rendering or retina extraction at either rate. | **Best sensor boundary.** It can define a real retina tensor and camera geometry for FlyVis or a simpler controlled model. Missing: photoreceptor adaptation/noise choices, spectral assumptions, and a validated transformation from compound-eye samples to neural inputs. |
| 3 | [Complete male visual-system inventory](https://doi.org/10.1038/s41586-025-08746-0) with [analysis code](https://github.com/reiserlab/male-drosophila-visual-system-connectome-code): data and analysis reference | A recent adult male optic-lobe inventory and connection rules are stronger anatomical coverage than a hand-picked motion subcircuit. Anatomical completeness does not determine synaptic signs, cellular dynamics, or behavior. | The cited repository is supplemental analysis code, not an end-user neural simulator or pretrained policy. Confirm the license of the exact data download and derivatives at acquisition; this review does not infer it from a GitHub repository. | No CPU/GPU execution claim is established for an embodied neural model. The repository’s analysis environment is not a real-time-control benchmark. | **Primary anatomical anchor for the visual portion of a whole MaleCNS baseline.** FlyVis or T4/T5 can remain controlled comparators or targeted extensions. Missing: cellular dynamics, source-to-target coordinate mapping, and a test that justifies each functional assumption. |
| 4 | [FlyWire visual-system parts list and wiring diagram](https://doi.org/10.1038/s41586-024-07981-1), [data guidelines](https://home.flywire.ai/guidelines): connectome data | The paper exhaustively enumerates optic-lobe intrinsic cell types and type-level wiring in the FlyWire v783 adult female dataset. It is biological structure, not activity, weights, or a visual-control package. | Query/data access is useful for cross-checking a selected circuit. FlyWire v783 public data are CC BY-NC 4.0 under the cited guidelines; an MIT wrapper would not remove that restriction. No pretrained control weights are supplied by this lead. | No CPU/GPU runtime claim applies to the dataset itself. | **Best independent anatomical audit.** Use it to compare a chosen visual subcircuit across sex/dataset and record discrepancies. Missing: a lawful downstream distribution plan, dynamics, sensory encoding, and motor interface. |
| 5 | [T4/T5 ON/OFF motion pathways](https://pmc.ncbi.nlm.nih.gov/articles/PMC6338461/) and the [T4 synapse-level connectome](https://elifesciences.org/articles/24394): empirical circuit constraint | These primary studies give synapse-level inputs and receptive-field organization for the canonical motion pathways, while showing why a simple Reichardt detector is a hypothesis/phenomenology rather than the full identified circuit. T4/T5 are a strong motion-validation target, not a whole-vision solution. | These papers and associated EM resources are evidence/data references, not maintained policy software or released weights. Reimplementation must cite the selected source and record every fitted parameter. | No embodied CPU/GPU benchmark is reported. A compact Reichardt-like model can be cheap, but that is an engineering inference, not a claim about the biological circuit. | **Best small falsifiable baseline.** Compare a declared T4/T5-inspired submodel with a Reichardt baseline on controlled moving-edge and optic-flow stimuli before broad visual scaling. Missing: retinal preprocessing, sign/time-constant fits, and a justified connection to descending action. |

### Vision decision

Use the complete male visual inventory as the anatomical anchor for a whole
MaleCNS neural baseline. FlyGym’s declared retina representation, FlyVis, and
T4/T5 comparisons are controlled interfaces or targeted extensions within that
anchor. Natural moving-edge, direction-selectivity, and optic-flow responses
are validation checks. A later novel visual task can be valid, but must report
the adapter’s extra information, actions, reward, and any trained decoder
separately from the biological circuit.

## Brain-to-body and control: five leads

| Rank | Lead and type | Biological support | Runnable material and terms | Hardware evidence | Fit and missing piece |
| --- | --- | --- | --- | --- | --- |
| 1 | [MaleCNS data portal](https://male-cns.janelia.org/) and [brain-and-cord control analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC13518251/): whole-CNS data foundation | Brain and VNC connectivity gives a route from visual/central pathways through descending neurons into motor circuits. The cited control analysis reports an adult female brain-and-cord connectome, while a MaleCNS baseline must pin and report its own exact release. The biological result supports distributed, parallel control; a connectome alone does not specify transmitter effects, dynamics, state, or learning. | The official portal supports download/query of annotations, synapses, skeletons, and images. Check the exact data release and attribution terms before acquisition or redistribution; this is data, not an executable controller or weights. | No neural-simulation CPU/GPU rate is established by the dataset or paper. | **Primary substrate.** Build a versioned whole MaleCNS neural baseline against its pinned anatomy; use the brain-and-cord analysis as cross-sex architectural evidence. Traceable vision → central-complex/LAL → DN → VNC circuits are controlled comparators or targeted extensions within it. Missing: cell model, synapse/neuromodulator assumptions, sensory encoder, motor readout, and tests for each functional assumption. |
| 2 | [DNa01/DNa02 steering circuit](https://pmc.ncbi.nlm.nih.gov/articles/PMC12279373/): physiology plus connectome-informed motor mapping | DNa02 bilateral activity difference predicts walking turn velocity; the study links its inputs to head-direction and sensory pathways and identifies different steering gains for DNa01 and DNa02. This is unusually direct brain-to-walking evidence, not proof that one pair controls all locomotion. | The paper is an evidence lead, not a maintained controller package, pretrained weight set, or public action API. Its reported recordings/connectome analyses should be traced to their source datasets before re-use. | No deployable CPU/GPU implementation or throughput claim is reported. | **Best first descending readout.** Map a declared left–right model signal to the existing two-channel FlyGym drive, then test monotonicity, sign, and perturbation response. Missing: faithful VNC transformation, units/calibration, and feedback from body state to the upstream circuit. |
| 3 | [Central-complex connectome](https://pmc.ncbi.nlm.nih.gov/articles/PMC9477501/) and [steering-circuit construction framework](https://doi.org/10.1371/journal.pcbi.1014009): data plus formal model | The CX connectome supplies synapse-level motifs for heading, sensory integration, and pathways toward descending neurons. The framework derives constrained steering families from population-code geometry. Neither alone identifies a complete motor decoder or validates a particular novel task. | Papers/model descriptions are not a packaged whole-brain controller or released policy weights. Record source data and any implementation license separately. | No CPU/GPU performance result applies to a deployed CX-to-body system. | **Best extensible central layer.** It can connect visual heading/optic-flow variables to DNa02-like outputs while keeping population representations inspectable. Missing: an exact chosen cell set, dynamics, goals/internal state, DN mapping, and causal ablations. |
| 4 | [DNp09 command network](https://doi.org/10.1038/s41586-024-07523-9), [DNp09 freezing evidence](https://pmc.ncbi.nlm.nih.gov/articles/PMC6135764/), and [BPN/P9 forward programs](https://doi.org/10.1016/j.neuron.2020.07.032): distinct descending-program constraints | DNp09’s downstream network is relevant to forward locomotion/freezing context; BPN and P9 initiate distinct forward walking programs. They are deliberately not collapsed into a generic “move” neuron: the experiments support distinct, state-dependent behaviors. | These are primary experimental sources, not a unified runnable package, public controller weights, or a license for motor data. | No control-rate CPU/GPU claim is reported. | **Best action-vocabulary audit.** Use them to prevent a fictional one-neuron action interface. Missing: a shared VNC/body decoder, the state variables that select programs, and an integrated model that preserves their differing effects. |
| 5 | [FlyGym hybrid turning controller](https://neuromechfly.org/tutorials/4d_turning_controller/) and [FlyBody](https://github.com/TuragaLab/flybody): engineering body/control baselines | FlyGym’s packaged hybrid controller is an engineered CPG, stepping-template, adhesion, and correction scaffold; it is not a brain or connectome model. FlyBody provides a detailed MuJoCo body and learned walking/flight task environments, but learned policies are not evidence of a fly neural mechanism. | FlyGym is Apache-2.0. FlyBody’s repository is Apache-2.0; its publication points to separate Figshare movement datasets, wing-beat data, and trained networks whose exact terms/checkpoints require an asset-level audit. | This project measured the current FlyGym CPU walking baseline separately. FlyBody’s core MuJoCo environment can be installed without ML extras; its README documents optional TensorFlow/Acme/Ray training extensions and CUDA-related setup, not a portable local CPU/GPU performance guarantee. | **Best honest embodied baseline.** Retain FlyGym as the fixed VNC/body adapter, and use FlyBody as a later independent body/learned-policy comparator. Missing: a biologically grounded neural interface and an adapter-contribution measurement; do not label either existing controller “brain-like.” |

### Control decision

An auditable control loop, usable within a whole-MaleCNS baseline and as a
controlled comparator when needed, is:

    declared retina / heading features
      → bounded visual or CX state
      → bilateral DNa02-like descending readout
      → explicitly calibrated FlyGym two-channel drive
      → recorded body and visual feedback

This is a reduction, not a claim that the current controller is a VNC or that
the selected neurons reproduce an intact fly. DNp09 and BPN/P9 should remain
separate comparison programs until a shared, evidence-backed VNC/body mapping
is specified.

## Capability-frontier protocol

Use natural behavior to test whether the whole baseline or a declared targeted
extension retains the constrained phenomenon: motion direction tuning, optic
flow, heading update, steering sign, or a descending-program distinction. Then
use novel environments only with an adapter ledger:

| Required record | Why it matters |
| --- | --- |
| Sensor transform and information added/removed | Separates fly-like visual input from task-specific privileged state. |
| Neural population and dynamics | Makes the claimed substrate inspectable rather than a generic policy hidden behind a fly label. |
| Motor transform and its calibration | Counts the contribution of the FlyGym/FlyBody adapter and body controller. |
| Training data, reward, weights, and compute | Separates learned capability from connectome or morphology claims. |
| Natural-reference and novel-task results | Shows both biological constraint and the additional competence frontier without treating either as proof of the other. |
| Matched ablations and simpler baselines | Tests whether the selected biological structure contributes beyond a generic decoder or task adapter. |

The immediate choice is a retained whole-MaleCNS neural engine paired with an
explicitly engineered downstream gait controller. Targeted probes and slices
serve as controls, diagnostics, or extensions within that engine. Test each
against natural references and retain enough provenance to say what any later
novel capability came from.
