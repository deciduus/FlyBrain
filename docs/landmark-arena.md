# Minimal landmark arena

The arena connects one actual MuJoCo object to the sensory input of the full
retained MaleCNS model. Its purpose is a small, inspectable place to measure
action and consequences before adding a learning rule.

## What exists

An amber cylinder is centered at `[12, 8, 1.5]` mm, with radius `0.75` mm and
height `3` mm. Its compiled position and dimensions are checked against the
sensory configuration. Thirty-six explicit leg contact pairs connect it to the
same physics model as the ground. An isolated drop probe observed actual native
contacts; that altered starting pose is a collision check, not learned approach.

The body service reports its actual thorax position and orientation. Inferred
retinal UV coordinates become rays in that frame; finite-cylinder intersections,
including its end caps, determine which receptors receive the assigned light.
Movement therefore changes the light sample through physical pose. The fixed
neural decoder receives spike counts only. No landmark bearing, desired turn,
reward, or target-distance correction is passed to that decoder.

The physical object is rendered in both a fixed arena overview and a body close
view. The camera switch changes the display only. Geometry, contact forces and
neural control continue on their existing clocks.

## Use the local arena

Choose the arena when starting the body service, before starting the brain
service. It is a constructor option; it cannot silently replace a running world.

```powershell
$env:FLYBRAIN_ARENA = 'landmark'
.\.runtime\flygym\Scripts\python.exe app.py
```

Start the neural service separately using the [runtime guide](live-brain-runtime.md).
In the [observatory](http://127.0.0.1:8767/), connect the body, select **Arena light**,
then **Play**. **Pause** holds the current state and releases the body lease.
**Reset** starts a fresh neural/body trial. **Arena view** and **Close view** share
the same physical state. Light level attenuates the retinal signal; it does not
change the rendered object's material. This permits a declared sensory-dark
comparison while preserving the scene.

An unset/empty `FLYBRAIN_ARENA` retains the original flat-ground world. Other
nonempty values are rejected. An explicit body disconnect removes the arena
metadata from current neural state and returns a landmark stimulus to background.

## What remains approximate

- The released connectivity is measured; neuronal dynamics remain the existing
  uniform LIF approximation with fixed weights and tonic lamina input.
- The inferred, overlapping UV eye views have no measured angular calibration.
  The ray convention declares world +Y left and image u increasing right.
- Rays originate at the thorax center proxy and use its measured full rotation.
  This is not a calibrated pair of compound-eye mounts.
- Intersections cover the single landmark only. Body self-occlusion, other
  occluders, scattering, spectral optics and photoreceptor physiology are absent.
- Assigned surface luminance and sensory attenuation are explicit experimental
  inputs. They are not a physically calibrated lighting model.
- The six-leg coordination remains the inherited gait controller. The neural
  adapter chooses two gait amplitudes; it does not yet command natural muscles.
- No reward, plasticity, learned association or successful navigation is claimed.

## Measurement boundary

The neural clock advances four 5 ms inputs per 20 ms body observation. For arena
light, each input record retains its exact luminance hash, the physical object
configuration, compiled-geometry check, measured sensor pose and ray-hit count.
The final body observation retains the resulting physical pose and environment.
Input pose is captured before the body step; it is not backfilled from the result.

The current replay interface stores heading only. Arena light therefore rejects
fixed/replayed-heading experiments: its input depends on full 3D position and
rotation. A future full-pose or full-retinal replay needs its own checked format.
Motor-zero and sensory-dark controls can already be compared from fresh starts;
their subsequent sensory sequences differ as the body trajectories diverge.

The [calibration report](../outputs/direction-calibration/report.html) explains
the current readout bias. The [world-frame orientation finding](findings/2026-09-13-world-frame-orientation.md)
tests a declared coordinate change separately from the new physical arena.

The [physical landmark finding](findings/2026-09-13-landmark-arena.md) records
the completed light, sensory-dark and zero-motor trials, the independent
regeneration of all 1,200 retinal arrays, and the separate native contact probe.
Both light and dark trials moved substantially; landmark-seeking is not yet
demonstrated.

## Next capability decisions

1. Preserve the fixed arena and its raw runs as the environment baseline.
2. Investigate the visual dynamics and tonic-input contribution to biased
   readouts, with cell-population and source-evidence checks. A constant
   behavioral correction would be an additional engineered controller.
3. Compare a biologically motivated sensory/dynamics revision against this
   baseline under reserved poses and cues, including sensory-dark and motor
   interventions. Keep the scoring independent of candidate selection.
4. Then define a small association/retention task, declared plastic parameters,
   learning signal and frozen/sham controls. Weight changes alone do not
   establish useful memory.

Functional antennae and wings extend this same sensor/body boundary, with
separate mechanical and biological evidence; their appearance does not count as
an additional sensory or motor capability.
