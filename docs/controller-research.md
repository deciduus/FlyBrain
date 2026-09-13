# Branch 1: causal tests and a predictive body controller

September 12, 2026 protocol, retained as a supporting body benchmark. The September 13 [brain-first shortlist](research/brain-first-shortlist.md) now defines the immediate research sequence: a whole retained-MaleCNS neural baseline. The [three-branch map](research-branches.md) records the wider directions. The existing viewer still runs a fixed FlyGym locomotion controller. No connectome, active-inference controller, or learning rule is loaded.

## The question

Can a controller maintain a useful model of its body, anticipate the consequences of an action, and revise its response when bodily feedback disagrees?

Start with leg/body sensing and corrective control. This makes the mechanism itself the subject of the experiment. The existing gait remains a declared motor prior while we investigate what a new component contributes. The first probe measures only its hand-authored corrective output. Later experiments can isolate contributions from neural structure, internal state, feedback, or plasticity.

## Three different uses of causality

| Claim | Required evidence | Present status |
| --- | --- | --- |
| We identify a causal effect inside the simulation | Change a specified mechanism while holding the comparison conditions fixed; record the outcome and manipulation checks | The first intervention probe below |
| The controller predicts consequences of its actions | Its action-conditioned predictions survive interventions excluded from model fitting; compare against a model that omits actions | Proposed |
| The controller learns or reasons about causes | It discriminates competing mechanisms by selecting informative actions, updates its model, and predicts new interventions | Later hypothesis; not established by reactive correction or a causal graph drawn by us |

An action-conditioned predictor can still learn correlations that fail after a mechanism changes. Interventional validation is therefore part of the controller experiment. A graph supplied by us is a structural assumption. A posterior changing over fixed hypotheses is state/model inference; learning parameters or causal structure requires a separate update rule and evaluation.

[Jiang and Lucas, 2024](https://doi.org/10.1007/s42113-023-00195-0), study active learning of causal relationships and more general causal assumptions in human experiments. Their model is a methodological reference for informative intervention selection, not evidence about fly cognition or a mechanism implemented here.

## What FEP contributes to the design

Use the free energy principle as a candidate theoretical lens. An executable active-inference model additionally needs explicit hidden states, observations, likelihoods, transitions, preferences, and an inference/action procedure. [Da Costa and colleagues](https://arxiv.org/abs/2001.07203) give a technical formulation for discrete state spaces. This does not establish that a particular implementation matches fly circuitry.

This is model-selection work after the fixed-controller probe. No active-inference package or controller is being added in this milestone.

For a specified joint model, variational free energy is

`F(q, o) = E_q[log q(s) - log p(o, s)]`.

This measures an inference objective, not fuel or actuator work. Its meaning depends on the chosen model and approximate posterior. A squared prediction error alone is insufficient to identify the full objective or explain action selection.

[Friston and colleagues' active-inference formulation](https://www.fil.ion.ucl.ac.uk/~karl/Active%20inference%20and%20epistemic%20value.pdf) considers both preferred outcomes and expected information gain when evaluating future actions. For our experiment, record these contributions separately. A feedback controller that merely corrects an error is a useful comparison; it does not demonstrate information-seeking behavior. Improving this one implementation would support a bounded controller result, rather than validating the entire principle.

[Tschantz and colleagues, 2020](https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1007805), provide an implementation reference for learning action-oriented models and comparing instrumental with epistemic behavior. Their illustrative chemotaxis task is explicitly not a biologically realistic account of that organism. Borrowing its inference method would not supply a fly-specific neural explanation.

## First executable step: measure the inherited corrective mechanism

The probe is a small factorial experiment on the current controller:

Run it independently of the browser service from the project directory:

```powershell
.\.runtime\flygym\Scripts\python.exe .\scripts\runtime_probe\probe_controller_interventions.py
```

This command now runs the reusable [controller-reference plan](../benchmarks/controller-reference.json) through the [experiment bench](bench-guide.md), retaining raw trials, trajectories, paired effects, and technical validation in a unique directory under `outputs/bench`. It prints that directory on completion. The original `outputs/probe/controller_interventions.json` remains the historical record discussed below. This is a headless research probe; it does not alter the playground's controller or controls.

| Condition | Full corrective output | Corrective output disabled |
| --- | --- | --- |
| Sham: no external push | Existing gait and corrections | Same gait, correction vectors zeroed |
| Fixed lateral push | Existing gait and corrections under perturbation | Same perturbation with correction vectors zeroed |

Disabling correction vectors removes the contribution of the controller's retraction/stumbling corrections to joint targets. It does not remove all bodily feedback: actuator control, contact physics, gait oscillators, and the adhesion schedule remain. This is a software mechanism intervention, not a biological lesion.

Predeclared setup: controller seeds 0, 1, and 2; 1.5 simulated seconds per trial; a world +Y force applied at the thorax body's center of mass with zero applied torque, starting at 0.5 seconds for 0.02 seconds; amplitude twice the simulated body's weight. Compute that weight from model masses and gravity and record the actual values and resulting impulse. Keep the original 0.0001-second physics/controller cadence. Include a repeated full-controller sham trial at seed 0. Each condition starts from a fresh, equivalently warmed body and reset controller. Do not choose a different pulse after seeing whether the comparison looks favorable.

Count each selected fly body once when computing mass; exclude environmental bodies. The force uses MuJoCo's `xfrc_applied` body wrench, whose application point is described in the [simulation documentation](https://mujoco.readthedocs.io/en/latest/programming/simulation.html). Record zero realized impulse in sham trials and distinguish the intended pulse from what was actually applied.

Measure final position, planar displacement, body tilt, time with the thorax local up-axis at least 90 degrees from world +Z, corrective activity, and integrated absolute actuator mechanical work in model units. Compute the last quantity as `sum_t sum_i abs(actuator_force[i] * actuator_velocity[i]) * dt`, over position actuators using MuJoCo scalar actuator force and transmission velocity sampled at a consistent simulation state. It excludes external push work and other actuator types, and is not biological metabolism. The tilt-duration metric is an inversion proxy, not a validated fall detector. Displacement is not task success. This probe does not report recovery time: that needs a declared reference, tolerance, and sustained-return window in a later protocol.

Record full-controller correction activity and its contribution to joint targets, as well as zero contribution in the ablated condition. Internal correction states still evolve in both conditions. Retain trajectories and the actual pulse schedule; an ablation comparison without evidence that its target was engaged has limited interpretability.

For each outcome `Y` and seed, report:

`push_effect_full = Y(full, push) - Y(full, sham)`

`push_effect_ablated = Y(ablated, push) - Y(ablated, sham)`

`interaction = push_effect_full - push_effect_ablated`.

The interaction measures how disabling this corrective output changes the push effect under these simulator settings. Its sign is meaningful only with the outcome's interpretation. Ablation is active from trial start, so full and ablated controllers may reach different body states by the time of the push. This is a whole-trial controller-by-push interaction, not an instantaneous comparison from identical pre-push states. Within each controller/seed pair, sham and push trajectories must match before the pulse.

Three controller seeds are an apparatus check, not a population estimate, learned-policy evaluation, or evidence of generalization. A null effect can mean the selected correction was unneeded or insufficiently engaged; the manipulation checks distinguish those possibilities from a failed implementation.

### First measurement, September 12, 2026

The corrected 13-trial run is saved in [the raw experiment record](../outputs/probe/controller_interventions.json). All technical checks in that run passed: repeat metrics and recorded trajectories matched exactly; paired sham/push prefixes matched before the pulse; actual targets and adhesion matched the appropriate reference controller; and every ablated trial had zero corrective output. Full-controller corrective output was active in every full condition.

Maximum whole-trial thorax tilt, in degrees:

| Controller seed | Full, sham | Full, push | Output disabled, sham | Output disabled, push |
| --- | ---: | ---: | ---: | ---: |
| 0 | 9.017 | 38.399 | 8.844 | 38.361 |
| 1 | 13.034 | 15.497 | 13.035 | 15.313 |
| 2 | 12.783 | 13.126 | 12.852 | 13.099 |

The full-minus-ablated interactions in push-induced maximum tilt were -0.135, +0.185, and +0.096 degrees for seeds 0, 1, and 2. Corresponding planar-displacement interactions were +0.00365, +0.00529, and -0.00241 mm. No trial reached the 90-degree inversion threshold. These small, mixed effects do not demonstrate a consistent benefit from the corrective output in this setting; they also do not establish equivalence or rule out benefits elsewhere. The larger response difference across controller initializations needs to be accounted for in later comparisons.

The measured force used 68 valid fly body IDs, total fly mass 0.00102431 in model units, gravity magnitude 9810, a +Y force of 20.0969622, and a realized impulse of 0.401939244 across 200 steps. Sham impulse was zero. A preliminary result that included FlyGym's negative root-ID sentinel in mass indexing was replaced by this corrected run; the force rule was unchanged. A separate post-run construction check verified that the selected body, original FlyGym mapping, and observation reader all identify body ID 1, `probe/c_thorax`. The subsequent indexing-robustness correction preserves that physical target.

The next scientific step is the proprioceptive predictor below. This result validates the measurement apparatus and describes the inherited controller; it contains no new learning or active-inference result.

## Next model: prediction before additional authority

The first new controller should operate through a documented proprioceptive pathway. Select measured sensory variables and circuit evidence before choosing a neural architecture. Internal beliefs about body state can be a computational hypothesis, but should not be assigned to named fly neurons without evidence.

1. **Define the model and sensing.** Specify joint/contact observations, encoding, noise, delays, latent variables, and action history. Distinguish simulator measurements used to score an experiment from signals available to the controller. Retain the inherited controller's privileged signals in the component accounting; hiding truth only from the new module does not make the entire system biologically sensed.
2. **Predict without controlling.** Run a compact predictor alongside the fixed controller. Fit on a declared set of trials, freeze it, and test predicted sensory consequences under held-out force directions, timings, and strengths. Compare with persistence, a model without action history, and a conventional state estimator of similar capacity. Report errors and uncertainty calibration. This stage establishes prediction quality and costs, not active inference.
3. **Grant bounded motor influence.** After prediction works, allow a documented residual adjustment to selected joint targets or reflex gains. Compare the same controller with its internal state reset, its update frozen, and its sensory feedback delayed. Keep observation access, action limits, tuning effort, and trial budget matched. Do not infer an advantage from the previous full/ablated gait comparison.
4. **Test action for information.** Construct two physical hypotheses that predict similar passive observations but different outcomes under an available probe action. First establish that the hypotheses are distinguishable under the allowed sensors and actions. Compare an expected-information-gain policy with the same model lacking that term and with a competent experiment-selection baseline. Score identification, subsequent control, and the cost of the probe.
5. **Add a specified learning rule.** Name which parameters change, on what signal and timescale. Compare frozen and plastic versions on retained and reversed conditions. Updating a belief about the current state alone must not be reported as synaptic learning.

A candidate active-inference implementation must record its generative model, factorization assumptions, preference distributions, inference equations, planning horizon, precision parameters, and any extra effort penalty. Publishing those choices makes the model testable and exposes where we supplied behavior. If a simpler estimator/controller performs equally well, retain it as an informative outcome and revise the scientific claim.

## Biological grounding and resources

Two primary fly studies support investigating proprioception while leaving room to test the particular mechanism:

| Source | Evidence relevant here | Limit on the transfer |
| --- | --- | --- |
| [Mendes et al., 2013](https://elifesciences.org/articles/00231) | Leg sensory inactivation impaired step precision while interleg coordination and tripod gait remained possible | Motivates separating a gait scaffold from sensory correction; it does not validate this software ablation or FEP |
| [Agrawal et al., 2020](https://elifesciences.org/articles/60299) | Central pathways process leg position, movement, and vibration; manipulations produced context-dependent postural or pausing responses | Selected pathways and preparations do not specify an entire freely walking controller |

Our proposed first model is a small probabilistic predictor of leg/body sensory residuals, with bounded gains on selected corrective outputs. Candidate hidden conditions include support, push, slip, or obstruction only if their sensory signatures can be distinguished under available actions. Those labels and the categorical model are engineering hypotheses, not named neural populations.

Leg joint angle and movement have a proprioceptive anchor in the femoral chordotonal organ literature. Contact, load, whole-body attitude, and a copy of motor commands each need their own sensory/pathway justification. Exact simulator pose is available for scoring; passing it to the model would be a privileged observation unless a justified sensor transformation is specified. Noise or delay added by us must also be labeled as a modeling choice until calibrated against physiology.

The mechanism audit should map every important variable or connection to measured anatomy/physiology, an inferred parameter, or an engineering choice. A connectome constrains wiring; it does not supply all dynamical parameters or a unique plasticity rule. The existing heading and mushroom-body references in [next experiments](next-experiments.md) remain candidates for additional capacities, alongside a closer audit of leg proprioception and motor feedback.

Keep the first predictor and residual controller small enough to benchmark on CPU. A 100 Hz model update is an initial engineering candidate, not a measured biological constant; it must be checked against the bandwidth of the selected signals. Their update cadence may differ from the physics/controller cadence only with the added latency documented and tested. Measure inference time, process memory, and simulation overhead separately. The current runtime measurements do not budget a new model, and the future 8 GB VRAM host is not yet a tested deployment target. Training and parameter sweeps run separately from the interactive viewer.

## Decision after the first probe

Use the result to verify that perturbation, mechanism ablation, and repeatable outcome recording work. Then select the proprioceptive model and its discriminating prediction. This is progress toward a grounded biomimetic controller; the probe itself introduces neither a new brain nor a general scientific or software agent.
