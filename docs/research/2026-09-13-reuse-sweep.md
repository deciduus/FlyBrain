# September 13 fly-project reuse sweep

All ten repositories in the supplied list were inspected as research leads.
This was a source and provenance review, not a benchmark of those implementations.
The current MaleCNS engine and its saved orientation result remain the baseline.

## Priorities for this project

| Need | Most useful lead | Decision |
| --- | --- | --- |
| Neural dynamics and execution correctness | [EON fly-brain](https://github.com/eonsystemspbc/fly-brain) | Use its shared stimulation experiments and cross-backend comparisons as a reference. It is not an embodied controller. |
| Neural-to-environment interfaces | [fly-brain-minecraft](https://github.com/blendi-remade/fly-brain-minecraft) | Borrow the explicit sensor frame, encoding, neural tick and motor-decoder boundaries. Its graph is fixed, and its action rules remain engineered. |
| Circuit anatomy and evidence | [FlyBrainLab](https://github.com/FlyBrainLab/FlyBrainLab), [Virtual Fly Brain](https://github.com/VirtualFlyBrain/VFB), [NeuroArch](https://github.com/fruitflybrain/neuroarch) | Use circuit/source/run relationships and anatomical queries. Defer their larger service stacks. |
| Memory experiments | [Fly-LSH](https://github.com/dataplayer12/Fly-LSH) | A small fixed retrieval comparator for a defined memory task. Sparse hashing alone is not learned synaptic memory. |
| Plasticity and multimodal controller ideas | [erojasoficial-byte/fly-brain](https://github.com/erojasoficial-byte/fly-brain) | Inspect its executable Hebbian updates and checkpoint pattern, while separately testing its authored sensors, behavior fallbacks, virtual flight and neural/body timing. Do not import it as a validated digital twin. |
| Lightweight browser observation | [snedea/flybrain](https://github.com/snedea/flybrain) | Selective UI inspiration. The bridge adds virtual VNC/motor behavior; learning is future work in the inspected implementation. |
| Experimental activity analysis | [FlyLFM](https://github.com/sophie63/FlyLFM) | Later reference for comparing measured and simulated activity under explicit preprocessing. It is an imaging-analysis project. |
| Continuing discovery | [awesome-fly](https://github.com/cobanov/awesome-fly) | Use as an index, then inspect each underlying source. It reinforces FlyVis, already in our visual-circuit shortlist. |

[FlyVis](https://github.com/TuragaLab/flyvis) remains the strongest focused visual
circuit reference in our existing shortlist: it provides connectome-constrained
visual-system models and pretrained examples. Initially compare its responses
separately. Coupling it later requires a defined replacement/interface boundary
with MaleCNS, whose optic-lobe neurons are already present; silently stacking the
two would duplicate part of the modeled visual system. Code, checkpoint, and data
terms still need separate records for the exact artifacts chosen.

## What changes next

The [orientation reference](../findings/2026-09-13-orientation-reference.md) found
0% time in the target zone under live heading feedback. That makes independent
cue-bearing and motor-direction calibration the immediate priority. Add proposed
plasticity only after a fixed-baseline test can distinguish adaptation from an
encoder, decoder, or direct behavioral fallback supplying the answer.

Current [FlyWire public-release terms](https://home.flywire.ai/guidelines) specify
CC BY-NC 4.0 for v783. The FlyWire-based repositories are therefore research
references, not assumed commercial data dependencies. The code licenses remain
separate: EON declares GPL-2.0-or-later with some differently licensed components;
MIT wrappers do not relicense their imported code or datasets. Our existing
MaleCNS provenance remains the basis for selecting artifacts here.

No new external brain implementation, model checkpoint, or dataset was installed
by this sweep. The separate local wing experiment used the existing FlyGym
integration and downloaded its official body mesh assets; that work is recorded
in the [wing evidence](../wing-rig-evidence.md).

## Detailed evidence

- [Core brain and embodiment audit](2026-09-13-reuse-sweep-core.md): pinned code paths, actual plasticity, sensory/action bypasses and timing.
- [Circuit, atlas and retrieval tools](2026-09-13-reuse-sweep-tools.md): mechanisms, source links and code/data terms.
- [Minecraft and browser demos](2026-09-13-reuse-sweep-demos.md): fixed dynamics, engineered behavior, and reusable interfaces.
