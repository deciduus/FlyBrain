# Anatomical constraints and developing autonomy

Design direction clarified September 13, 2026: work from an anatomical part's
interaction with the world inward toward sensory transduction, neural state,
learning and action. Apply the same account to the visible body and the
software. This is a way to organize evidence and interfaces, not a fixed build
order or a catalog of prewritten behaviors.

```mermaid
flowchart LR
    World[Light, chemicals, surfaces, air] --> Interface[Eye facets, antennae, body surfaces]
    Interface --> Sense[Transduction, adaptation, neural afferents]
    Sense --> Brain[Measured wiring with explicit dynamics]
    Brain --> State[Persistent activity and candidate plasticity]
    State --> Brain
    Brain --> Motor[Neural output and declared actuator mapping]
    Motor --> Body[Articulated body, contact and air forces]
    Body --> World
    Body --> Interface
```

## What a functional module must account for

Each module should carry the information below when it is implemented. Store
measured values with their source, specimen and uncertainty; preserve derived
quantities and assumptions separately. Missing parameters stay missing until
an experiment chooses and labels an approximation.

| Layer | Required account | Useful intervention |
| --- | --- | --- |
| Physical placement | Attachment frame, geometry, orientation, permitted motion, mass/inertia where relevant | Change pose or mechanical constraint while retaining the sensor/controller |
| Environmental coupling | Optical rays and angular response; concentration transport; contact or aerodynamic model, as applicable | Remove or alter the relevant physical signal |
| Transduction | Input/output units, range, response function, noise, latency and adaptation state | Compare intensity, timing and conflicting signals |
| Neural interface | Exact cell IDs/types, source coverage, connection/dynamics assumptions and injected quantities | Remove or perturb a declared pathway without changing the task |
| Internal state and learning | State lifetime, plastic parameters, update rule, teaching signal and reset/persist policy | Freeze plasticity; erase only activity or only learned parameters |
| Motor expression | Neural readout, actuator mapping, effort/range limits, delay and resulting physical feedback | Preserve neural output while disabling or perturbing its physical effect |

The same coordinates and articulated state should drive both sensing and
rendering. An image of antennae, wing motion or a viewing cone is an observer
of declared geometry; its appearance does not establish a sensory or mechanical
effect. Conversely, a calibrated sensory field must remain observable even
when a simpler render is used to conserve resources.

## Current anatomy ledger

| Part or function | Available now | Required extension |
| --- | --- | --- |
| Eyes | Inferred retinal UVs and pose-dependent finite-cylinder rays | Evidence-based eye axes/mounts and acceptance dynamics; explicit cross-specimen mapping and coverage |
| Antennae | Future functional branch in the roadmap | Joint/mount geometry, justified chemical or mechanical sensing, named neural afferents and contribution tests |
| Legs and body | Physical gait, contact, body pose and observed joint state | Body afferents reaching the neural model and a more grounded descending/motor mapping |
| Wings | Separate tethered articulated reference | Air forces, physical limits, sensing and neural control in the same continuing organism |
| Neural system | Retained MaleCNS graph, uniform fixed dynamics and current experimental sensory/readout boundary | Cell/circuit physiology tests, persistent model state, and justified plasticity |
| Learning and autonomy | Candidate mechanisms and evaluation designs | Acquired choices and retention under changed conditions; attribution to the developing controller |

The [eye calibration evidence](research/2026-09-13-compound-eye-calibration.md)
and [visual dynamics evidence](research/2026-09-13-visual-dynamics-evidence.md)
already separate two different gaps: geometry and neural response. Improving
one does not silently validate the other.

## Where decisions originate

An adapter can transform coordinate frames, convert units, sample a physically
defined signal and apply actuator constraints. Its contribution must be
recorded. If an adapter chooses a goal, steers toward a target, recalls an
answer or switches among prewritten behaviors, that computation belongs in the
engineered-controller account rather than being credited to neural learning.

Keep the inherited gait as a visible experimental baseline while developing
neural control. An evaluated candidate must not silently fall back to a
successful rule when its output is weak or wrong. A stability stop or explicit
manual takeover should be logged and scored under the declared trial policy.
Such events cannot disappear from a success statistic.

Biological structure may supply inherited capabilities. The goal does not
require randomizing useful anatomy or forcing every reflex to be learned.
Distinguish a biologically justified mechanism, an engineered motor prior and
a capability acquired through experience. Test each claimed contribution by
changing the relevant component while keeping the rest of the experiment
comparable.

## Keep learning active as a research priority

Optics, antennae and mechanics will continue to improve. Learning experiments
can progress in parallel wherever their sensory, circuit and output boundaries
are explicit. A component-level conditioning trial may use declared synthetic
stimulation while a physical sensor is being calibrated; it must retain that
scope in its claims.

The next learning design should identify the candidate circuit and actual
plastic parameters, then declare acquisition, delayed retention, cue reversal
and changed-condition tests with frozen and sham controls. The result should
explain how experience changes subsequent choices. A checkpoint alone is
external persistence; a curve of changing weights alone is not useful memory.

This architecture supports the full [organism goal](organism-goal.md). It should
help biological constraints shape increasingly autonomous computation without
turning the project into a collection of convincing-looking behavior scripts.
