# Ergod Fly

A personal research playground for biomimetic AI anchored in measured fly-brain connectivity, exploring both natural capabilities and what can transfer to unfamiliar environments.

Status: a live MaleCNS service now runs the full retained graph: **166,700 neurons and 25,582,938 directed connections**. Its neural readouts can drive the FlyGym/MuJoCo body through an explicit experimental adapter. Directional beacons use body-heading feedback; the optional physical landmark arena uses full body pose and finite-object retinal rays. Dynamics and readout weights remain fixed; learning is off and natural walking competence is unvalidated.

**Project goal, currently paused by the user:** a [persistent biomimetic organism](docs/organism-goal.md), integrating sensing and action, learning and retention, then testing transfer to unfamiliar bodies and tools. The [sprint status and restart backlog](docs/sprint-status.md) records the September 13 checkpoint. The live service remains a fixed-weight baseline; isolated conditioning experiments are accounted for separately. The [brain-first shortlist](docs/research/brain-first-shortlist.md) compares five leads per category; [brain runtime evidence](docs/brain-runtime-evidence.md) records the first experiment.

## Run the brain experiment

Start the body and neural services in separate terminals:

```powershell
.\scripts\start.ps1
.\scripts\start_brain.ps1
```

Open the [live neural observatory](http://127.0.0.1:8767/), select **Connect body**, choose an input, and press **Play**. **Pause** freezes the neural run and releases the body connection. **Reset** clears neural state and also resets the body when body connection is selected. Manual body controls take over immediately. The [live runtime guide](docs/live-brain-runtime.md) documents the measured circuit readouts, engineered gait adapter, exact stepping, and recording API.

The 3D soma observer shows 139,662 measured cell-body positions and the model's actual sparse spike counts. A further 27,038 cells remain explicitly unplaced. The [anatomy audit](docs/anatomy-data-audit.md) documents the coordinate and coverage limits. The [bounded experiment API](docs/live-brain-runtime.md#bounded-orientation-experiments) compares live heading feedback with fixed and paired replay controls, including removal of motor output.

The [first paired orientation reference](docs/findings/2026-09-13-orientation-reference.md) completed 900 observations per condition. In that reference, the original live-feedback adapter did not enter the declared target zone. The result is retained as a baseline for sensory/motor calibration; no learning or successful natural orientation is claimed.

The subsequent [independent direction calibration](docs/findings/2026-09-13-direction-calibration.md) measured both boundaries separately. The fixed neural readout favors one turn direction under dark retinal input and all tested legacy beacons. The [minimal landmark arena](docs/landmark-arena.md) now supplies a physical object, contact geometry and pose-dependent retinal rays for the next behavior experiments. Learning remains off. Antennae are documented as a future functional sensing branch in the [roadmap](docs/research-branches.md#antennae-as-a-future-sensing-and-action-branch).

The [tonic-input intervention](docs/findings/2026-09-13-tonic-input.md) separates that imposed background current from visual input. A [neural checkpoint](docs/findings/2026-09-13-neural-persistence.md) now reproduces exact continuation across fresh processes; body and learned-parameter persistence remain separate work. The [anatomical architecture](docs/anatomical-architecture.md) records how physical and biological constraints should shape sensing and learning without hiding engineered behavior.

The [highlight workflow](docs/live-highlights.md) captures a short left/right/beacon experiment and composes actual neural measurements and body frames into a shareable MP4, with its raw evidence retained locally.

The [brain response report](http://127.0.0.1:8766/) shows recorded background, left-retinal, and right-retinal trials. The left trial repeated exactly after fresh construction. These are short fixed-dynamics runs, not a live display or a validated visual system.

```powershell
.\scripts\brain_runtime_setup\run_probe.ps1
.\scripts\start_brain_report.ps1
```

Each invocation saves a new run under `outputs/brain-probe`. To reproduce the isolated Windows neural setup, run `.\scripts\brain_runtime_setup\setup.ps1`; it downloads the pinned source and approximately 1.1 GB of official data. Its packages and compiler remain separate from the FlyGym environment. See the [runtime evidence](docs/brain-runtime-evidence.md) for exact versions, checks, and limits.

## Start the local playground

From this directory in PowerShell:

```powershell
.\scripts\start.ps1
```

Then open [Ergod Fly on this machine](http://127.0.0.1:8765). The terminal owns the local service; press Ctrl+C to stop it. The service listens on loopback only.

The local environment is already installed on the development machine. For a fresh setup, use Python 3.12-3.14:

```powershell
.\scripts\setup_runtime.ps1 -PythonExecutable 'C:\path\to\python.exe'
```

Dependencies and model caches live under `.runtime`. Initial model setup may download meshes. Direct dependencies are pinned in `requirements-runtime.txt`; this is not a complete transitive dependency lock.

## Try it

1. Select **Walk straight**, **Curve left**, or **Curve right**. Selecting a cue also starts the simulation.
2. Select **Rest** to stop driving the locomotion controller while physics continues, or **Pause simulation** to freeze simulation time.
3. Select **Reset trial** to return to the same starting state, paused and resting, with controller seed 0.

Use **Closer** for image magnification or **Expand view** for a larger observation window. Live body readings show thorax posture and six model knee angles beside their commanded targets. Grip reports the adhesion command, not confirmed ground contact. The observer reads existing simulator state without choosing actions or learning; the [signal audit](docs/proprioception-audit.md) explains the biological motivation and its limits.

The **Recorded runs** panel opens saved benchmark reports and appended research notes. Those records describe separate experiments; moving the live fly does not create a saved bench run.

The measured distance is horizontal displacement from the starting point, not path length. Equal forward drive can still drift sideways. The optimized runtime targets real time; the displayed simulation-speed factor reports measured progress and can fall below 1x when the machine cannot keep up.

Manual body trials automatically pause after 30 simulated seconds or 60 active wall seconds. The neural bridge instead advances the body in explicit 20 ms requests and waits between them, allowing longer connected experiments. Reset starts a new trial. The browser displays initialization or connection failures explicitly rather than substituting a prerecorded fly. Initial loading includes warming the compiled controller so its first action does not trigger compilation.

## What has been measured

The revised controller keeps the original physics and controller timestep and reaches 1.19-1.44 times real time in short unrendered trials, approximately 12-15 times faster than the upstream implementation measured in the same process. Upstream and optimized endpoints differ by less than 2.9e-11 mm across the tested forward, left, right, and idle trials; repeated optimized resets reproduce the forward endpoint exactly. Live rendering and pacing have separate costs. These are local measurements, not deployment capacity or VRAM measurements.

A five-second live service check measured **0.97x real time** and approximately **21 rendered frames per second** at 640x480. After adding the observation view, short checks measured **0.82x with the live page open** and **0.99x while viewing a static report**, with about 21 published frames per second and 343 MiB process memory. These viewing conditions affect workload; this is not an isolated observer-cost comparison. The browser checks for new frames at up to 20 Hz. GPU memory use remains unmeasured. See the [observation evidence](docs/observability.md) for the measurements and limits.

See [runtime evidence](docs/runtime-evidence.md), [experiment design](docs/first-experiment.md), and [component provenance](docs/provenance.md). To reproduce the movement probe:

```powershell
.\.runtime\flygym\Scripts\python.exe .\scripts\runtime_probe\smoke_flygym.py
```

The probe writes its real rendered image and raw measurements under `outputs/probe`.

## Direction agreed on September 12, 2026

Start here in the standalone FlyBrain project for personal experimentation. The immediate goal is to discover what is interesting to watch, influence, and return to. The Ergod Fly name is a working concept.

A possible later home is an optional, gamified experience accessible through both Ergod's Discord Activity and its dashboard. Joining the experience should be an explicit choice, and its purpose should be understandable before opening it.

Activity and dashboard could provide access to the same experience and saved state, with controls appropriate to each surface. This is a future integration direction, not a change to the Ergod application or an implementation commitment.

## Exploration direction

The body scene exposes locomotion cues and repeatable trials. The neural observatory adds continuous full-graph activity, interactive retinal inputs, an optional body connection, and saved measurements. Food placement and an agent interface remain optional environment experiments. Show enough information to understand what the model is responding to as each capability is added.

Keep the measured connectome central to model selection. Clearly distinguish a physics model, a conventional trained controller, a connectome-based controller, and a replay. Label learning only when an actual learning process is running; moving or firing neurons alone does not establish learning.

The [research branch map](docs/research-branches.md) establishes three directions:

1. **Grounded biomimetic controller: active.** Begin with the retained MaleCNS wiring and explicit neural dynamics; investigate sensing, bodily feedback, learning, and memory around it. Natural-reference tests anchor later capability exploration. Causal reasoning and free-energy/active-inference models remain testable research candidates.
2. **Transfer to software tools: documented for later.** Test whether a resulting controller can acquire or retain competence through a bounded agent harness, including possible Ergod integration.
3. **Alien scientist / space chemist: exploratory.** Keep an imaginative research direction spanning astrobiology, biochemistry, materials, propulsion, and novel engineering, with explicit hypotheses and checkable calculations or experiments.

The earlier [controller research protocol](docs/controller-research.md) remains a supporting benchmark and separates our causal tests from causal reasoning by the controller. Its walking tests do not gate brain work. The current procedural gait remains supporting machinery underneath the neural readout; no Ergod integration is implemented.

Wings are part of the natural-capability direction. They are fixed geometry in the current walking model. The [wing-control roadmap](docs/wing-control-roadmap.md) identifies FlyBody as a candidate flight reference and separates wing mechanics, air forces, sensory feedback, and learned control. Its first proposed test measures wing/force response before attempting stabilization; flight is not implemented here yet.

See [next experiments](docs/next-experiments.md) for the broader brain-first rationale, candidate circuits, and connections to the earlier biomimicry inquiry.

## Record and compare experiments

The modular [experiment bench](docs/bench-guide.md) saves a separate attempt for every run: declared assumptions and parameters, source/version fingerprints, raw trial measurements, technical checks, and append-only findings. Its first plugin reproduces the fixed-controller intervention; future plugins can use other models and environments.

```powershell
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench run benchmarks/controller-smoke.json
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench list
```

The smoke plan checks the pipeline. The longer `benchmarks/controller-reference.json` plan replicates the known 13-trial reference. Neither introduces learning. See [findings and next decisions](docs/findings/README.md) and the [outside research ledger](docs/external-research.md) for evidence, candidate tools, and the distinction between biological constraints and our engineering choices.

## Stack and remaining candidates

| Component | Candidate | Reason to investigate |
| --- | --- | --- |
| Environment and locomotion | [FlyGym / NeuroMechFly](https://github.com/NeLy-EPFL/flygym) | Selected for the initial local body-and-controller baseline. |
| Body and flight tasks | [flybody](https://github.com/TuragaLab/flybody) | Detailed MuJoCo body and walking/flight training environments. |
| Whole-connectome data | [MaleCNS](https://male-cns.janelia.org/download/) | Measured wiring with attribution licensing that is a better starting point for possible commercial use. |
| Neural implementation reference | [DOOMFLY](https://github.com/nftechie/doomfly) | Connectome simulation, input/output adapters, and explicit experimental limitations. |
| Browser presentation | Local HTML/CSS/JavaScript + native renderer frames | Implemented for the first baseline; [Three.js](https://github.com/mrdoob/three.js) remains an option for richer interaction later. |

FlyGym and flybody do not both need to be installed. A whole-connectome simulation is additional integration work, not an automatic feature of either body framework. The first viewer uses MuJoCo-rendered images from a local Python service.

## Possible next layers

1. Save and revisit an environment or trial; capture a replay or shareable result.
2. Give an agent a small tool interface: observe, place food, change a stimulus, start a trial, and record results. The simulation runs continuously between agent actions.
3. Let multiple people influence and watch one shared simulation.
4. Explore Activity/dashboard integration after the standalone experience is worthwhile.

## Reuse notes from the initial source sweep

FlyGym and flybody publish Apache-2.0 repository licenses. DOOMFLY's original code is MIT, with separate third-party terms. Review the exact versions, meshes, dependencies, datasets, and checkpoints chosen for any distributable prototype.

[FlyWire v783 public data](https://home.flywire.ai/guidelines) is CC BY-NC 4.0; an MIT wrapper does not remove that restriction. [MaleCNS](https://male-cns.janelia.org/download/) publishes CC BY terms. Preserve attribution and record transformations when importing data.

These are source-review notes from September 12, 2026, not a completed dependency audit or evidence of runtime performance.
