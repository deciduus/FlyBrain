# Persistent MaleCNS activity reaches a physical body

## Question and implementation

Can the complete retained MaleCNS graph run continuously, expose its actual sensory inputs and neural activity, and move the existing MuJoCo body through a declared readout? This is a connection and observability experiment. It does not test learning or claim that the chosen output cells naturally govern this gait.

The model contains 166,700 neurons and 25,582,938 directed edges. Its approximate LIF dynamics and synaptic parameters are fixed. Four 5 ms input intervals produce one 20 ms neural observation; that observation supplies two gait amplitudes for exactly 20 ms of body physics. The detailed circuit equations and source boundaries are in the [live runtime guide](../live-brain-runtime.md).

The first short retinal audit found activity in DNp20 and DNpe017 but none in the chosen DNa02/DNp09/MDN natural-role readouts. The current body adapter therefore uses the public DOOMFLY visual-neuron BCI equations, while keeping the quiet comparator visible. This is an explicit engineering choice, not evidence that those responsive neurons are natural gait controllers.

## Observations

- The initial connected service trial advanced the full neural model and body through 101 acknowledged steps, totaling 2.02 simulated seconds. See the runtime guide for its endpoints and measured wall time.
- The live lifecycle check is preserved at `outputs/live-brain/e2e-verification.json`: both clocks advanced while connected, pause detached the body and held both clocks for 600 ms, reset returned both to zero, and a manual body command revoked neural control without automatic reacquisition.
- The native body remains paused between explicit neural requests. That waiting state is part of the stepping contract, not a stopped neural run.
- Left/right population inputs are externally selected stimuli. Only the beacon currently uses physical heading to change the next neural input. A left/right demonstration alone does not demonstrate feedback-dependent navigation.
- The successful highlight attempt `20260913T063427925150Z-live` retained 300 state samples and 293 JPEG frames with no capture errors. Its linked neural run `20260913T063427Z-d32126d8` completed 425 observations, each containing four 5 ms input records, totaling 8.5 simulated seconds in a 24.922-second recorded wall window (approximately 0.34 simulated seconds per wall second). The inspected clip preserves that wall window. The final connected sample was approximately 39.526 mm from the first connected position; that is displacement, not path length. Source hashes and learning-off state were independently checked in the attempt's `analysis.json`.

The completed code passed 43 unit tests, JavaScript syntax checks, and live browser checks for body rendering, input selection, play/pause, and the centered camera. A separate recording attempt interrupted by a service restart remains at `outputs/live-demo/20260913T062849731975Z-live` and was excluded from the highlight.

The live presentation and capture tools use actual local state and rendered physics frames. The sensory image is binned from the luminance supplied to the model, using an inferred retinal map. It is not a rendered biological visual experience. Captured neural, body, and frame requests occur sequentially, with separate timestamps; they are not an atomic measurement.

## Interpretation and next experiments

The connection makes the model interactive and creates a place to test richer embodiment. It does not yet establish natural sensorimotor competence, memory, adaptation, or transfer to tools. The procedural gait still supplies the leg coordination.

1. **Trace the quiet motor pathway.** Inspect the supported sensory-to-descending-neuron paths, assumptions about sign and gain, and upstream activity before changing the output mapping. A circuit perturbation can test reachability; successful forced activation alone would not establish natural sensory control.
2. **Test the feedback contribution.** Compare the beacon with live heading, fixed heading, and a previously recorded heading sequence under declared held-out beacon angles. Record path, heading, retinal input, circuit activity, and failures. This distinguishes an effect of bodily feedback from a visually engaging turn or an input replay.
3. **Expand the bodily interface.** Add sensory channels and motor degrees of freedom only with explicit anatomical/reference support and an observable intervention test. Wings require flight mechanics and sensory feedback as well as articulation; a wing animation would not satisfy that experiment.
4. **Introduce learning as a separate mechanism.** Select a circuit-grounded plasticity rule and retention test, compare frozen weights with plastic weights, and test after reward removal. Keep this separate from the current fixed-model demonstration.

Natural-reference experiments anchor the design while leaving later software-tool transfer and unfamiliar environments open. A null or unstable result stays in the record and informs the next design decision.

The proposed [visual-orientation protocol](../behavior-next.md) makes the next behavior question concrete, including feedback controls, held-out conditions, and a parallel circuit investigation.
