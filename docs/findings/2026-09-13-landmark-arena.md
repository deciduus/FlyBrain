# Physical landmark sensorimotor baseline - September 13, 2026

The minimal arena now connects a compiled MuJoCo cylinder, measured body pose,
geometry-derived retinal input, the retained 166,700-neuron graph, and applied
gait commands. The three-condition run validates that connection. It does not
establish landmark-seeking, learning, calibrated fly vision or natural motor
control.

## Evidence and conditions

Canonical run: `20260913T080923530530Z-landmark-smoke`.

- [Summary](../../outputs/landmark-bench/20260913T080923530530Z-landmark-smoke/summary.json)
- [Manifest and source provenance](../../outputs/landmark-bench/20260913T080923530530Z-landmark-smoke/manifest.json)
- [Independent retinal regeneration](../../outputs/landmark-bench/20260913T080923530530Z-landmark-smoke/independent-vision-audit.json)
- [Raw actions](../../outputs/landmark-bench/20260913T080923530530Z-landmark-smoke/raw-actions.jsonl)
- [Declared plan](../../benchmarks/landmark-smoke.json)
- [Physical geometry and contact probe](../../outputs/landmark-body/20260913T080559-707238400Z/manifest.json)

Each condition began with fresh neural and body state, then advanced two
simulated seconds: 100 body observations at 20 ms, each containing four 5 ms
retinal inputs. All conditions used live measured position and full orientation.
Arena light used unit landmark intensity and zero background. Sensory dark
attenuated the retinal light to exactly zero while retaining the physical
scene. Zero motor retained arena light and the neural decoder but applied zero
to both gait drives.

The conditions evolve independently. Their subsequent body poses, retinal
samples and neural inputs are not paired. The uniform LIF dynamics, fixed
weights and tonic lamina input remain unchanged; sensory darkness does not
remove that tonic input.

## Observations

| Condition | Retinal rays intersecting object | Planar displacement | End heading |
| --- | --- | --- | --- |
| Arena light | 0-18; 32 distinct retinal arrays | 8.922 mm | -0.8503 rad |
| Sensory dark | 0-18 geometrical hits; all retinal values zero | 9.243 mm | -0.6887 rad |
| Zero motor | 16-17; 2 distinct retinal arrays | 0.0638 mm | +0.00645 rad |

Displacement is start-to-end horizontal distance, not path length or progress
toward the landmark. Heading is the measured world yaw. Positive yaw points
from +X toward +Y. The zero-motor body's small residual movement is compatible
with physical settling; all applied commands were exactly `[0, 0]`, while the
decoder produced nonzero commands during the condition.

The monitored DNa02, DNp09, MDN and MN9 channels remained quiet. Movement came
through the existing fixed readout and gait adapter. Both illuminated and dark
conditions moved substantially, which does not support a landmark-seeking
claim. The [direction calibration](2026-09-13-direction-calibration.md) documents
the existing readout bias.

![Native arena frame after the illuminated trial](../../outputs/landmark-bench/20260913T080923530530Z-landmark-smoke/arena_light-end-arena.jpg)

## Validation and limits

The runner completed all three conditions without a failed check. Observation
sequences, simulated times, full graph size, compiled geometry, sensor pose and
runtime source hashes were checked. Runtime sources were unchanged across the
run. Every input record saves the pre-step sensor pose and object geometry.
An independent pass regenerated all 1,200 retinal arrays from these records:
all exact float32 hashes and ray-hit counts matched. This establishes
reproducibility of the implemented ray model, not biological eye calibration.

The cylinder has 36 explicit leg contact pairs in the compiled physics model.
A separate relocated-fly drop probe observed contact at 8.5 ms and finite
forces. This altered starting pose checks collision capability; it is not
evidence that the fly approached or touched the object autonomously.

The ray model uses a thorax-center proxy and inferred retinal UV coordinates.
It tests the finite cylinder's sides and caps, with assigned surface luminance.
Measured compound-eye mounts, calibrated optical fields, self-occlusion,
spectral response and photoreceptor physiology remain absent. The decoder
receives neural counts, not a landmark bearing or desired motor command.

Two simulated seconds took approximately 7.7-8.7 seconds per condition in this
instrumented run. Reported neural-process RSS was approximately 369-377 MiB.
These are local observations, not a real-time result, whole-system memory
measurement or GPU benchmark.

The dashboard source checks passed, and native MuJoCo frames were inspected.
Browser visual QA remains pending explicit permission after automatic approval
review rejected browser inspection under the earlier computer-use cancellation.

## Decision

Retain this as the physical-environment baseline. Investigate the visual
dynamics, tonic input and circuit selection behind the biased response before
adding a steering correction or learning rule. Compare a biologically motivated
revision under reserved poses and cues, preserving darkness and motor
interventions. Repeated cue-dependent behavior across those conditions would
support a stronger claim than this pipeline check.

Functional antennae are a documented future branch: mechanical mounts and
movement, explicit sensory inputs and biologically justified circuit mappings,
followed by controlled behavioral tests. They are not implemented here. See the
[arena guide](../landmark-arena.md) and [branch roadmap](../research-branches.md).
