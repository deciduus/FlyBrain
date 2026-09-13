# Ergod Fly

A personal playground for exploring a simulated fly, its environment, and eventually an agent that can experiment alongside you.

Status: concept and stack exploration. No simulator has been installed or run in this project yet.

## Direction agreed on September 12, 2026

Start here in the standalone FlyBrain project for personal experimentation. The immediate goal is to discover what is interesting to watch, influence, and return to. The Ergod Fly name is a working concept.

A possible later home is an optional, gamified experience accessible through both Ergod's Discord Activity and its dashboard. Joining the experience should be an explicit choice, and its purpose should be understandable before opening it.

Activity and dashboard could provide access to the same experience and saved state, with controls appropriate to each surface. This is a future integration direction, not a change to the Ergod application or an implementation commitment.

## Proposed first experience

One fly in a small browser-visible environment. Place food, adjust an environmental stimulus, observe the response, and reset a trial. Show enough information to understand what the fly is responding to.

Treat connectome-based behavior as a specific feature to investigate. Clearly distinguish a physics model, a conventional trained controller, a connectome-based controller, and a replay. Label learning only when an actual learning process is running; moving or firing neurons alone does not establish learning.

A useful first milestone is a locally runnable scene with one repeatable interaction, an explanation of what controls its behavior, and measured resource use. That should inform the engine choice before adding persistence, agent tools, or multiplayer.

## Stack candidates, not yet selected

| Component | Candidate | Reason to investigate |
| --- | --- | --- |
| Environment and locomotion | [FlyGym / NeuroMechFly](https://github.com/NeLy-EPFL/flygym) | Sensory inputs, scene composition, controllers, and browser-viewer work. |
| Body and flight tasks | [flybody](https://github.com/TuragaLab/flybody) | Detailed MuJoCo body and walking/flight training environments. |
| Whole-connectome data | [MaleCNS](https://male-cns.janelia.org/download/) | Measured wiring with attribution licensing that is a better starting point for possible commercial use. |
| Neural implementation reference | [DOOMFLY](https://github.com/nftechie/doomfly) | Connectome simulation, input/output adapters, and explicit experimental limitations. |
| Browser presentation | [Three.js](https://github.com/mrdoob/three.js) | Interactive scene and optional neural-activity view. |

FlyGym and flybody are candidates to compare; using both is not a requirement. A whole-connectome simulation is additional integration work, not an automatic feature of either body framework. Browser rendering and server simulation are a working architecture proposal, subject to the first local experiment.

## Possible next layers

1. Save and revisit an environment or trial; capture a replay or shareable result.
2. Give an agent a small tool interface: observe, place food, change a stimulus, start a trial, and record results. The simulation runs continuously between agent actions.
3. Let multiple people influence and watch one shared simulation.
4. Explore Activity/dashboard integration after the standalone experience is worthwhile.

## Reuse notes from the initial source sweep

FlyGym and flybody publish Apache-2.0 repository licenses. DOOMFLY's original code is MIT, with separate third-party terms. Review the exact versions, meshes, dependencies, datasets, and checkpoints chosen for any distributable prototype.

[FlyWire v783 public data](https://home.flywire.ai/guidelines) is CC BY-NC 4.0; an MIT wrapper does not remove that restriction. [MaleCNS](https://male-cns.janelia.org/download/) publishes CC BY terms. Preserve attribution and record transformations when importing data.

These are source-review notes from September 12, 2026, not a completed dependency audit or evidence of runtime performance.
