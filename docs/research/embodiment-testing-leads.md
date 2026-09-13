# Five supporting tools for a brain-centered experiment

September 13, 2026. These are laboratory and embodiment tools, not five
additional biological brain models. Their job is to inspect the measured
anatomy, expose sensory and motor boundaries, and measure consequences.
Repository terms below describe code; data, meshes, checkpoints, and task
assets need their own provenance when selected.

| Priority | Lead | Role and biological boundary | Reuse terms and hardware evidence | Decision |
| --- | --- | --- | --- | --- |
| 1 | [neuPrint / neuprint-python](https://github.com/connectome-neuprint/neuprint-python) | Query identified cells, annotations, and connections; verify the neurons chosen for stimulation and readout. It supplies anatomical evidence, not dynamics. | BSD-3-Clause client. MaleCNS data terms remain separate. The [official download guide](https://male-cns.janelia.org/download/) documents authenticated API access and bulk files; API use requires an account/token. No neural-runtime performance claim applies. | Use for circuit identity/provenance where needed; public bulk tables can support the first importer without an API account. |
| 2 | [Neuroglancer](https://github.com/google/neuroglancer) | Inspect EM, segmentation, and skeletons against identified cells. A 3D brain display is an anatomical viewer, not proof of simulated neural activity. | [Apache-2.0 code](https://github.com/google/neuroglancer/blob/master/LICENSE); hosted volume terms separate. Browser WebGL visualization has its own graphics/memory cost, unmeasured here. | Open selected anatomy for inspection; avoid making the viewer a required always-on part of the neural runtime. |
| 3 | [FlyGym / NeuroMechFly](https://github.com/NeLy-EPFL/flygym) | Articulated body, physical feedback, and a place to test declared sensory/motor adapters. Its engineered gait must remain visible in claims of neural control. | Apache-2.0 repository. FlyGym 2.1.0 is installed here with MuJoCo 3.9.0. Walking measurements are in [observability](../observability.md); the [live neural bridge](../findings/2026-09-13-live-neural-body.md) and [landmark sensory loop](../findings/2026-09-13-landmark-arena.md) now have recorded evidence. Calibrated biological vision and natural neural gait control remain unvalidated. Version 2 features must be checked in the installed API before relying on older tutorials. | Retain as the current body adapter. Neural experiments can run independently of rendering or gait. |
| 4 | [flybody](https://github.com/TuragaLab/flybody) | MuJoCo body with flight and walking tasks; a candidate for wings, air forces, and later flight-control experiments. It does not supply MaleCNS or an automatic brain-to-wing mapping. | Apache-2.0 repository. Core physics and optional learning dependencies are separate. No local installation or CPU/GPU training result was established in this review. | Strong flight reference after choosing the brain boundary; measure body-only cost before adding training or a second renderer. |
| 5 | [MuJoCo](https://github.com/google-deepmind/mujoco) | Integrates physical body/environment dynamics and exposes actuation and sensor state. Physical fidelity depends on the selected model and force assumptions. | Apache-2.0 main engine. Version 3.9.0 is already running here. The [release page](https://github.com/google-deepmind/mujoco/releases) now lists newer releases, but no upgrade is required for the brain audit. | Keep the validated runtime stable while evaluating the neural engine independently. |

Blender 5.2.1 LTS was verified locally. It is available for inspecting or
authoring geometry and presentation assets. It is not required for the first
neural run, and a more detailed mesh does not add learning, sensory processing,
or biological motor control.

## Resource boundary

The future Ergod constraint is approximately **8 GB VRAM**, light CPU load,
and spare GPU capacity. System-RAM capacity is a separate unknown. Measure
neural stepping, graph loading, physics, and rendering separately and together.
Use an explicit run budget and allow a lower display rate independently of
the neural timestep. Do not quietly prune the graph or slow neural time to
make a display appear realtime.

These tools have not established that a whole embodied brain meets the future
deployment target. The first profile should establish where the cost actually
lies before choosing GPU acceleration, reductions, or serving architecture.
