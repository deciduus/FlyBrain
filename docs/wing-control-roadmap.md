# Wing-control roadmap

**Date:** 2026-09-12. This is a source and model audit only. No flight simulation, installation, training, or performance claim was made.

**September 13 update:** the [isolated wing-rig probe](wing-rig-evidence.md) now
compiles the installed experimental FlyGym/FlyBody integration with full meshes
and verifies six wing joints under bounded pitch commands. It provides a v2
transfer for a focused Blender inspection. The historical audit below describes
the earlier state; the working walking runtime still uses fixed wing geometry.

## Verified current capability

The current runtime constructs FlyGym's `NeuroMechFly` with `Skeleton(..., JointPreset.LEGS_ONLY)` and `ActuatedDOFPreset.LEGS_ACTIVE_ONLY` in the installed `flygym_demo/complex_terrain/common.py` (`make_locomotion_fly`, lines 48-90). The fast controller therefore has 42 leg position outputs and six adhesion outputs (`flybrain/controller.py`, lines 242-300). The NeuroMechFly rigging contains left and right wing meshes and masses (`.runtime/flygym/Lib/site-packages/flygym/assets/model/neuromechfly/rigging.yaml`, lines 53-81), so the viewer can show wings, but this construction does not add wing hinge joints, wing actuators, flapping kinematics, or aerodynamic forces. The visible wings are therefore appearance/body geometry, not a flight capability.

FlyGym's installed `NeuroMechFly` documentation explicitly points to `FlyBody` as the alternative with wing and abdomen degrees of freedom. Adding six wing DoFs to the current leg model would still require a validated wing inertia/hinge model, force actuators, air interaction, wingbeat timing, and flight-specific sensing. It would not become flight-capable by adding joints alone.

## What FlyBody contributes

The official [TuragaLab/flybody repository](https://github.com/TuragaLab/flybody) is Apache-2.0 code. Its core model and environments are separate from optional TensorFlow/Acme and Ray training extensions ([README installation notes](https://raw.githubusercontent.com/TuragaLab/flybody/main/README.md), lines 57-103). Code terms do not settle the terms for Figshare flight datasets, base wingbeat patterns, or pretrained controller weights; those assets require a separate license/provenance check before redistribution. No FlyBody package or asset was installed here.

FlyBody's `fruitfly.xml` defines three hinge joints per wing, force actuators for those six joints, inertial and fluid proxy ellipsoids, and a 0.1 ms physics step ([XML wing joints](https://raw.githubusercontent.com/TuragaLab/flybody/main/flybody/fruitfly/assets/fruitfly.xml), lines 3, 54-74, 375-396, 826-831). Its flight task uses a [WingBeatPatternGenerator](https://raw.githubusercontent.com/TuragaLab/flybody/main/flybody/tasks/pattern_generators.py) that repeats one three-angle wing cycle and exposes frequency modulation. `FlightImitationWBPG` adds the generated wing controls to force actions, while `vision_guided_flight` supplies eye input and target height/speed ([flight task](https://raw.githubusercontent.com/TuragaLab/flybody/main/flybody/tasks/flight_imitation.py), lines 14-24, 52-55, 110-139; [environment factory](https://raw.githubusercontent.com/TuragaLab/flybody/main/flybody/fly_envs.py), lines 26-91, 180-228).

The accompanying Nature study describes a 102-DoF body and a phenomenological, stateless, quasi-steady fluid approximation covering added mass, viscous drag/resistance, Magnus lift, and Kutta lift; it explicitly omits wing flexibility, turbulence, and vortices ([Vaxenburg et al. 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12310536/), lines 254-264). Its flight controller is a fixed wingbeat generator plus a trainable MLP, and the baseline pattern alone does not stably hover without feedback (lines 284, 395-400). This is a useful reusable flight benchmark, not proof that the learned policy is a natural or neural/connectome controller.

## Biological control boundary

Wing articulation is the joint configuration. Flapping kinematics are the time-varying stroke, pitch, and deviation trajectories. Aerodynamic physics maps wing and body motion to forces and torques. Flight stabilization is a feedback problem over body angular velocity, gravity/visual cues, wing/halteres, and actuator timing. A learned policy is an additional controller layer. These should remain separately logged and ablated.

Primary flight work supports rapid haltere-mediated feedback: Dickinson reports that body rotation changes wing stroke amplitude and frequency, and that haltere ablation removes the equilibrium reflex ([1999](https://pmc.ncbi.nlm.nih.gov/articles/PMC1692594/)). Haltere and visual inputs can also combine as weighted sensory feedback ([2021 study](https://pmc.ncbi.nlm.nih.gov/articles/PMC7893272/)). These findings motivate a future sensor interface; they do not justify feeding omniscient simulator angular velocity to a controller and calling it a haltere.

## Recommended route

Use FlyBody's flight imitation and vision-guided flight environments as a separate reference/benchmark if the exact code, data, and weight terms are acceptable. Preserve the current FlyGym branch for grounded locomotion and proprioception. Adding wing DoFs locally is worthwhile only as a controlled mechanics experiment after the following boundary is explicit:

1. **Body:** six wing hinges, inertial parameters, ranges, and mesh provenance.
2. **Wingbeat:** recorded base pattern versus generated approximation, phase/frequency convention, and left-right asymmetry.
3. **Air:** force/torque model, coefficient provenance, omitted phenomena, and whether forces are stable under timestep and coefficient perturbations.
4. **Sensors:** declared body angular velocity, gravity, visual, wing, and haltere proxies with delays/noise; no privileged state hidden under biological language.
5. **Controller/evaluation:** open-loop WPG, simple reflex/state-space baselines, then learned policy. Measure lift-to-weight, attitude error, crash/height outcomes, and actuator work separately.

The first concrete experiment should instrument a wing-capable model's six joint angles, velocities, torques, generated fluid force/torque, body angular velocity, and wingbeat phase under a fixed pattern. Apply small, paired left-right asymmetry and body-rotation perturbations, then verify force response and recovery metrics before any closed-loop stabilization. The future roughly 8 GB VRAM/CPU-light target remains a resource budget; it is not a measured capacity for this stack.
