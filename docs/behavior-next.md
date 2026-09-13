# Next behavior experiment: visual orientation

Status: original orientation protocol, now implemented and measured. The
[first reference](findings/2026-09-13-orientation-reference.md) and
[world-frame follow-up](findings/2026-09-13-world-frame-orientation.md) preserve
the mixed results. The [physical arena](findings/2026-09-13-landmark-arena.md)
adds geometry-derived sensory input. The [organism goal](organism-goal.md)
records the current direction; the protocol below remains the design rationale.

## Purpose

Test whether the neural-to-body loop can produce reliable orientation using its sensory input, and whether physical feedback contributes to that result. The current connection already advances persistent neural state and a physical body. The next evidence should concern performance under varied conditions rather than visual appeal.

## First task

A world-fixed visual cue appears at a declared bearing. The controller receives the sensory encoding, not the target angle or desired motor action. After an initial orientation period, the cue changes bearing. Measure angular error and time spent oriented toward the cue, response time after the change, body stability, and failures. Preserve raw trajectories and circuit activity.

The first sensory encoder can be the existing heading-dependent beacon, with its inferred-retinal-map limitation declared. This tests an engineered sensory interface. Later comparisons can replace that encoder with a better-supported visual model while holding the experiment constant.

## Comparisons

- **Live feedback:** returned physical heading determines the next encoded retinal input.
- **Fixed feedback:** the same cue schedule is encoded using the initial heading throughout the trial.
- **Recorded feedback:** replay the input sequence from a paired completed trial into a freshly reset model, independent of the current body's motion.
- **Neural-output intervention:** hold or remove the declared neural drive. This checks the implemented causal route; it is not independent evidence that the decoder is biologically natural.

Use matched resets and declared conditions. Select tuning conditions in advance, then evaluate on cue bearings and transition timings kept out of tuning. Choose the success tolerance and observation window before reading the held-out results. Keep failed or unstable runs in the same report as successful ones.

## Parallel circuit investigation

The current movement decoder uses responsive DNp20/DNpe017 signals and an engineered gait adapter. The chosen DNa02/DNp09/MDN comparator was quiet in the initial input audit. Trace the relevant pathways and activity before replacing the adapter or changing gains. Record each intervention and its biological justification. Do not describe an optimized input/output trick as a recovered natural motor circuit.

An anatomical activity viewer should reveal where simulated spikes occur and how their timing relates to the input and movement. Its coordinates must come from a declared anatomical source; inferred layout coordinates need a different label. Visualization remains an observer, with no hidden influence on the controller.

## What would count as progress

Consistent held-out orientation, a measured effect of the live-feedback condition, and an explainable circuit response would support the next embodied behavior layer. Mixed or null effects would identify where to inspect the encoder, neural dynamics, readout, or gait. Neither outcome by itself establishes learning.

For learning, add a separately justified plasticity mechanism in a supported circuit and compare it with frozen weights. Evaluate retention after feedback or reward removal and behavior under changed conditions. Generic plasticity across every synapse is not the default merely because the graph is available.

The longer-term tool-use and unfamiliar-environment branches remain open. Transfer tests should follow measured capability and retention, rather than assigning language or planning competence to the existing neural simulation.
