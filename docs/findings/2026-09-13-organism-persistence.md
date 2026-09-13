# Whole-organism checkpoint: exact continuation of brain, damping, plasticity, decoder, controller and body

One atomic, hash-bound, non-pickle file now saves the damped native brain, its
short-term depression and adaptation state, the candidate plasticity state, the
readout decoder memory, the gait controller state and the MuJoCo body state
together, and a fresh process resumes all of them with the same subsequent
spike counts, joint trajectories and final state arrays. This is external
persistence for the current organism implementation. It does not demonstrate
learned memory, and it does not yet save the two live runtime services, which
still run the brain and the body in separate processes.

## Evidence

- [Canonical run](../../outputs/organism-persistence/20260913T195438284681Z-dd929a8b/result.json)
- [Independent repeat](../../outputs/organism-persistence/20260913T195502114045Z-bc204ea3/result.json)
- [Implementation](../../flybrain/organism_checkpoint.py)
- [Reproduction probe](../../scripts/probe_organism_persistence.py)
- Tests: `tests/test_organism_checkpoint.py` (brain runtime) and
  `tests/test_organism_checkpoint_body.py` (body runtime)

### Brain side: damped full graph, synthetic constant current, no body

Both runs used the full retained graph (166,700 neurons, 25,582,938 edges,
3,335 retinal inputs) through `flybrain.damped.Damping` with the stage 1
constants (depress factor 0.77, recovery 1006 ms, no adaptation), a
ten-edge `CandidateEligibilityPlasticity` instance (eta 0.5, enabled) and a
four-readout `FixedReadoutDecoder`. Two hundred cells chosen with seed 3 plus
the ten plasticity pre-cells received 15 units of constant current in 5 ms
steps. Capture, resume and parent were distinct processes (canonical run PIDs
69072, 52016 and 70820; repeat 23712, 70524 and 71084).

After twenty steps (100 ms, cursor 1000) the checkpoint held pending delayed
spikes in 18 queue slots, 9,082 cells with depressed resource (minimum
0.01396), all ten plastic edges changed after one observed teacher spike, and
nonzero decoder rates. The uninterrupted process then ran twenty more steps
(105 ms to 200 ms; per-step spike totals 1245, 826, 662, 376, 143, 125, 146,
33, 122, 68, 23, 131, 49, 21, 137, 44, 24, 140, 38, 24). The fresh process
built a baseline brain, damping, decoder and no plasticity, restored the file,
and matched:

- every one of the 25 state digests immediately after restore (13 native state
  arrays, cursor, simulated time, cumulative spikes, the full weight vector,
  three damping arrays, plastic base weights, current weights, trace and
  counters, decoder rates);
- every suffix spike-count vector hash, count and simulated time, and the
  combined state digest after each step;
- every final digest at 200 ms.

The two runs are also identical to each other in every state and spike hash;
only the file digests differ, because the manifest records its creation time.

### Body side: FlyGym body, gait controller and a toy damped brain in one file

The body runtime cannot import the full graph engine's environment and the
brain runtime cannot import MuJoCo, so the joint-file demonstration uses a
six-cell toy `NativeBrain` with damping and a decoder next to the real
flat-ground fly (MuJoCo 3.9.0, 0.1 ms timestep, `FastHybridTurningController`,
`FastObservationReader`), the same construction as `FlyRuntime`. After 400
physics steps under drive (1.0, 1.0) with seven active contacts, one file
saved the sections `body`, `controller`, `damping`, `decoder`, `neural` and
`world` (body time 0.090 s, toy cursor 400). Two fresh processes restored it
and ran 200 more steps.

- With the stored pending observation fed to the first controller step, all
  26 digests after restore, all 200 per-step digests (integration state, body
  time, five controller arrays, toy neural, damping and decoder arrays) and
  the final digests matched exactly in both runs.
- With the plain restore (observation read after `mj_forward`), the first
  observation differed from the uninterrupted branch by 1.410e-3 mm in thorax
  height, 2.630e-4 mm in tarsus height and 1.583e-3 in heading, with equal
  contact forces; the 200-step trajectory still matched exactly in both runs
  because those differences did not change any thresholded retraction or
  stumbling decision on this trajectory. This is a measured, trajectory
  dependent coincidence, not a guarantee.

## Persistence boundary

Restored exactly by `load_organism_checkpoint`:

- **neural**: the unchanged `flybrain.neural_checkpoint` archive (voltage,
  synaptic state, refractory counters, current and previous drive, delayed
  event queue and counts, spike counts, luminance filter, active set and
  flags, lazy-update clocks, cursor, simulated time, cumulative spikes),
  embedded as bytes and loaded through `load_checkpoint` with all of its
  identity and consistency checks;
- **damping**: `resource`, `resource_time`, `adapt` and the four parameters,
  bound to the kernel source hash, the binary hash and `damped.py`, read and
  written through the public attributes without changing `flybrain/damped.py`;
- **plasticity**: the `export_state` archive, restored with `import_state`
  into a new instance returned on the result; restoration order is
  plasticity, then neural, so the neural weight identity matches the plastic
  weights;
- **decoder**: `FixedReadoutDecoder.rates` with its readout table compared;
- **controller**: CPG phases, magnitudes, retraction, stumbling and
  persistence, with the fixed CPG and spline parameters compared;
- **body**: the MuJoCo `mjSTATE_INTEGRATION` vector (time, positions,
  velocities, actuator state, warm start, controls, applied forces, mocap,
  user data), with the compiled model signature and sizes compared, followed
  by `mj_forward`; optionally the 64-value pending controller observation;
- **world**: a caller-supplied JSON description compared for equality.

Every array is listed with dtype, shape and SHA-256, the manifest carries a
digest over all sections, embedded archives carry their own digests, the file
is written to a temporary and published by exclusive link, loading uses NPZ
without pickle, and every section present in the file must have a destination
and every destination a section. Tested rejections (existing destination,
missing destination, changed world, changed damping parameters, corrupted
array, missing array, edited manifest, invalid source state) leave the target
unchanged and publish nothing.

Not restored, and not claimed:

- **A full-graph brain and the body in one process.** The existing services
  run the graph in the brain environment and the body in the body
  environment behind HTTP (`BodyBridge`, `FlyRuntime`), and neither service
  exposes its live objects to the other. The joint file above therefore holds
  a toy brain with the real body; the full-graph file holds no body. A whole
  running individual needs either an in-process body or a bridge-level state
  export, and neither exists.
- **Service state.** `NeuralRuntime` and `FlyRuntime` pause flags, bridge id
  and sequence numbers, stimulus and pulse schedules, experiment
  configuration, replay headings, recordings, anatomy activity caches, wall
  clock timers and the trial origins are not captured, and neither service has
  a save or resume command.
- **MuJoCo derived quantities.** Kinematics, contacts and constraint forces
  are recomputed by `mj_forward` at the restored state, one physics step newer
  than what the uninterrupted loop would read. Exact first-step controller
  input needs the stored pending observation, which `FlyRuntime` does not
  consume; the plain path's continuation matched here only because no
  threshold decision changed.
- **The renderer, cameras and frames**, and the landmark arena runtime: the
  probe used the flat-ground world; the landmark arena's compiled geometry can
  be passed as the `world` description but was not exercised.
- **Weights outside the plastic edge set, the graph, source files and
  binaries** are identity-checked, not stored.
- **The retinal luminance path.** Both protocols drove the damped kernel with
  explicit current; the pinned `NativeBrain.step` luminance encoder was not
  stepped here (it is covered by the earlier neural-only runs).

## Runtime note

During this sprint the shared damped kernel binary at
`.runtime/brain/flybrain-native/libneural_damped.dll` was rebuilt by another
session from a different `kernel_damped.cpp` (build record source hash
`a7490130...`, this tree's source `32d6e70e...`). Both probe runs and all
tests therefore used a private build of this tree's source made with
`scripts/build_damped_kernel.py --output .cache/flybrain-native/libneural_damped.dll`
(binary `17b9eed6...`), passed through `FLYBRAIN_DAMPED_KERNEL` or
`--damped-kernel`; the checkpoint records the kernel source, binary and
`damped.py` hashes and refuses a different kernel on restore. `tests.test_damped`
errors against the shared binary for this reason and passes against the
private build when it is preloaded with `flybrain.damped.load_kernel`.

## What this unlocks and what remains

Conditioning and behavior experiments can now retain or deliberately erase
the whole in-process organism, including sensory adaptation and learned
parameters, and distinguish a reset from continued dynamics across all of
them. It remains a short exact-continuation check for this native build and
these protocols; it does not prove indefinite stability, cross-platform
numerical equivalence or compatibility with a future engine, damping or
plasticity revision, and it does not make the live observatory resumable.
Backlog priority 4 keeps two open items: a bridge or in-process path that
puts the full-graph brain and the body in one file, and service-level save
and resume.
