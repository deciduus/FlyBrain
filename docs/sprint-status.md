# FlyBrain sprint checkpoint

September 13, 2026. **Goal resumed.** The user restated the organism vision
(integrated organism, learning organism, capability frontier) and asked to
proceed with no skips or workarounds and no predefined behavior. Backlog
priority 1 is now done; see below. None of the three levels of the
[organism objective](organism-goal.md) is complete.

## What exists at this checkpoint

- The retained 166,700-neuron MaleCNS graph can drive the physical FlyGym/MuJoCo
  body through a declared neural-to-gait adapter. The body supplies an existing
  gait controller; natural motor competence and useful learned behavior remain
  unvalidated.
- The physical landmark arena converts scene geometry and full body pose into
  recorded retinal inputs. The [tonic-input experiment](findings/2026-09-13-tonic-input.md)
  found a dependence on imposed lamina drive. Simply reducing that drive did
  not fix useful vision. Current rays and neural visual dynamics are approximate.
- [Two fresh-process neural continuation runs](findings/2026-09-13-neural-persistence.md)
  matched pending events, subsequent spikes and every final mutable-state hash.
  This preserves neural computation; it is separate from learned memory and
  does not yet restore the complete body/controller/world.
  The [organism persistence finding](findings/2026-09-13-organism-persistence.md)
  extends the exact fresh-process continuation to damping, plasticity, decoder,
  gait controller and MuJoCo body in one hash-bound file; the full-graph brain
  and the body are still checkpointed from separate runtime processes.
- The [eye geometry inspection](research/2026-09-13-compound-eye-calibration.md)
  extracted measured facet/ray data for comparison. Registration to this head,
  transduction and reuse terms still need resolution before a runtime replacement.
- The current sprint adds a source-led candidate conditioning mask, explicit
  neural-current input, bounded synaptic plasticity, parameter persistence,
  and a frozen experiment with neural and timing controls. Its evidence and
  limitations are recorded in the [conditioning finding](findings/2026-09-13-conditioning.md).

**Diagnosis (resumed sprint):** the [cue ignition finding](findings/2026-09-13-cue-ignition.md)
shows the retained graph is bistable. Fewer than about 16 driven KC cells leave
the graph silent and the MBON unreached; 16 or more, at any current that fires
a cell, ignite one global state of about 16,200 neurons in which the teacher
fires at 330 Hz. All conditioning arms ran inside that state, so the rule's
timing terms never mattered. No intermediate regime exists in this proxy.
Any fix is a declared physiological hypothesis (see backlog row 1).

The [olfactory route finding](findings/2026-09-13-olfactory-route.md) then
used the fly's own input door: all 53 ORN types ignite the proxy at the source
weight with a 100 percent Kenyon cell response. The
[olfactory calibration finding](findings/2026-09-13-olfactory-calibration.md)
tested the source's free weight (0.7 to 0.15) and its declared ambiguous-sign
option. Neither yields a settled, sparse, odor-specific regime. A persistent
antennal-lobe loop between cholinergic local neurons and projection neurons
survives to the lowest scale. Published paired recordings say that lateral
excitation is electrical and that the proxy lacks depression and adaptation.
The [damping spec](research/2026-09-13-damping-spec.md) declared universal
short-term depression (Nagel and Wilson 2014 constants) with an exact-parity
kernel. The [stage 1 finding](findings/2026-09-13-damping-stage1.md): the
graph now switches off after every odor, but a 120 ms ignition burst still
recruits 78 percent of Kenyon cells before depression can act, and afterwards
nothing downstream of the driven ORNs fires. The [ignition-origin finding](findings/2026-09-13-ignition-origin.md) verified
the source's per-contact gain against paired recordings at ORN-to-PN (ratio
1.02) and traced the burst to cholinergic local neurons. The
[eLN correction finding](findings/2026-09-13-eln-correction.md) removed their
chemical output onto projection neurons, as recorded by Yaksi and Wilson 2010:
Kenyon cell responders fall from 100 percent to 6 to 8 percent, partly
odor-specific, MBON11 and PPL101 respond. The [stage 2 finding](findings/2026-09-13-damping-stage2.md) adds
spike-frequency adaptation fitted to Seki et al. 2010: the Kenyon cell code
stays in range (5.6 to 7.2 percent, odor-specific) but the local neuron
cluster still self-sustains at 130 to 290 Hz against a measured 10 to 60 Hz.
The [eLN cluster finding](findings/2026-09-13-eln-cluster.md) shows the 137
cholinergic local neurons form a closed loop (1.6 mV per spike, 478 units of
mutual input per cell) that sustains itself with every projection neuron
silent; the measured eLN-to-PN coupling (0.6 mV per spike) is close to the
source graph's 0.43 mV, so the unitary size was never the defect.
The [measured antennal lobe finding](findings/2026-09-13-measured-antennal-lobe.md)
puts every retrieved measurement in at once (spikelets, gap coupling with
electrical load, adaptation fitted to the coupled cells' own recordings): the
graph now returns to silence after every odor, the late-odor Kenyon cell
response is 2.7 to 4 percent and partly odor-specific; an 82 percent onset
burst in the first 200 ms remains, because the probe's constant-current onset
is unphysiological. Current best olfactory comparator:
benchmarks/olfactory-route-measured-gap-adapt.json.

**Previous sprint outcome:** the candidate rule and saved parameters work mechanically,
but this attempt does not establish selective learning. Forward, backward,
unpaired and no-teacher-current conditions all depress all 792 selected edges
to the same floor. The teaching neuron fires without scheduled teaching input.
Frozen-weight and fresh-weight-reset controls reproduce baseline responses
exactly. Across the two runtime environments, 119 distinct tests pass.
The final independent data audit passes 176 checks. The implementation is
checkpointed locally in commit `00920f9`; the accompanying findings, audit and
pause/backlog records are saved in the following local documentation checkpoint.

## Parallel work merged this sprint

Three helper branches were merged after review of their reports and tests:

- `flybrain/odor_world.py`: odor sources in the arena, a cited diffusion plume,
  a two-odorant receptor mapping (declared fallback for DoOR), bilateral antenna
  sampling, and measured ORN transduction dynamics (Gorur-Shandilya 2017 receptor
  model, Nagel and Wilson 2011 spike filter). See
  [odor-world spec](research/2026-09-13-odor-world-spec.md).
- `flybrain/body_afferents.py`: leg joint angle, velocity, load and touch mapped
  by annotation rule onto 2,281 mechanosensory cells; wings and halteres remain
  unmapped because the body exposes no such joints. See
  [body afferents finding](findings/2026-09-13-body-afferents.md).
- `flybrain/organism_checkpoint.py`: one hash-bound file restoring brain,
  damping (including gap junctions), plasticity, decoder, controller and body
  exactly in fresh-process tests. The full-graph brain and the body still run
  in separate processes. See
  [organism persistence finding](findings/2026-09-13-organism-persistence.md).

None of these has been run against the full graph inside the live organism yet.

## What training is responsible for

Experience should change useful relationships between sensory activity and
consequences. We supply physical interfaces, neural dynamics, innate structure
and a declared update mechanism. The model must acquire the resulting response
through the recorded experience; no desired action, cue label or hidden route
is passed into the current plasticity rule. Measured connectivity does not
by itself specify receptor chemistry, learning dynamics or natural motor control.

## Restart backlog, in decision order

| Priority | Next investigation | Evidence needed before progressing |
| --- | --- | --- |
| 1 | **Done:** global ignition explains the conditioning result; uniform weight scaling, the ambiguous-sign option and universal depression alone are each insufficient. Depression is kept (it removes the persistent state). Per-contact gain verified at ORN-to-PN; eLN-to-PN chemical output removed per paired recordings; Kenyon cell sparseness now in the published range without depression. Stage 2 adaptation (Seki 2010) done: odor code in range, cluster still sustains. eLN-to-PN coupling read from Yaksi 2010 Fig. 4C and tested; the closed eLN-to-eLN loop is the last self-sustaining structure. All measured antennal-lobe values and the measured ORN onset are in the proxy ([measured onset finding](findings/2026-09-13-measured-onset.md)); the graph settles, late-odor Kenyon cell response 3.8 to 7.3 percent with no cell common to all odors; a lobe-wide onset burst remains and is a network-gain property. The [slow inhibition finding](findings/2026-09-13-slow-inhibition.md) adds the measured GABA-B share on projection neurons: the first graded, odor-specific regime (0 to 7.6 percent Kenyon cells per odor, no shared cell, settling in 8 of 10). **Declared brain configuration: benchmarks/olfactory-route-measured-slow.json.** The [odor conditioning finding](findings/2026-09-13-odor-conditioning.md) reran the learning probe on it with odor cues: plasticity is now confined to the cue's own Kenyon cells (about 200 of 792 edges, not all), but the teacher neuron responds to odor on its own, the MBON readout has no variance estimate, and the rule-chosen cue pair overlaps. The [timing-rule finding](findings/2026-09-13-timing-rule.md) replaced the candidate rule with the measured Handler 2019 kernel and matched the teaching protocol to the source; the rule behaves as measured, but MBON11's odor response was carried by fast dopamine input. The [modulator-zero finding](findings/2026-09-13-modulator-zero.md) silences modulator wires: the regime holds, potentiation now reaches the readout (backward arm 3.6 spikes from 0), but the baseline is zero because KC drive alone does not reach MBON threshold. The [MBON drive finding](findings/2026-09-13-mbon-drive.md) shows gain is not the lever (16x gives 17 spikes against a measured 118 in 1.4 s): projection neurons of the driven glomerulus stop 200 ms into the odor because the lobe-wide onset burst leaves slow inhibition and adaptation behind. The [spikelet-removal finding](findings/2026-09-13-spikelet-removal.md) removes the double-counted electrical kicks (onset burst gone, lobe settles, PNs under-fire under universal adaptation) and then restricts adaptation to measured classes (PNs recover but a slow whole-brain state appears everywhere). Whole-brain targets are now collected in [whole-brain-targets.md](research/2026-09-13-whole-brain-targets.md): PN spontaneous 3 to 5 Hz, KC about 0, MBON-gamma1pedc 5 to 10 Hz, P-EN 4 Hz, evoked activity back to baseline within 1 to 2 s, walking raises global activity; the proxy violates them by being exactly silent at rest and by never decaying once active. The [resting-state](findings/2026-09-13-resting-state.md) and [rest-inhibition](findings/2026-09-13-rest-inhibition.md) findings: with measured spontaneous ORN drive the graph rests stably with PN 3 Hz, KC 0, LN 10 to 16 Hz, MBON 2 Hz, matching targets by class; but resting slow inhibition on projection neurons (a 40 to 65 times leak conductance) blocks every odor response. The measurements are now collected in [presynaptic-inhibition.md](research/2026-09-13-presynaptic-inhibition.md): lateral inhibition is mostly presynaptic on ORN terminals (GABA-B), cuts ORN-to-PN transmission to about 25 percent within 250 ms and holds 30 to 40 percent through a 1 s odor, recovers by 2 s, saturates per glomerulus (15 to 97 percent); blocking both receptors depolarizes PNs by only 4 to 5 mV at rest; LN spontaneous rates in vivo are 2 to 10 Hz. The [presynaptic runs finding](findings/2026-09-13-presynaptic-runs.md) applied the cap, the presynaptic factor and the measured PN-to-eLN strength: rest is now 5 to 8 times the targets (PN 24 Hz, LN 44 Hz) and odors do not change PN rates; the remaining resting drivers are PN-to-PN and eLN-to-iLN, both unmeasured here. The audit is in [al-class-pairs.md](research/2026-09-13-al-class-pairs.md) with the model side in outputs/al-class-pairs.txt. Ranked measured departures to declare next: (1) PN-to-PN: paired recordings find transmission only between sister PNs of one glomerulus and negligible between glomeruli (Kazama and Wilson 2009), while the graph gives every PN 34 PN partners; declare heterotypic PN-to-PN edges zero, check sister pairs from the annotation; (2) glutamatergic LN-to-PN: zero unitary connections in 65 pairs (Liu and Wilson 2013) against 3,608 graph edges; (3) eLN-to-iLN: proxy 1.3 to 4 times the measured coupling (Yaksi 2010); (4) iLN-to-PN fast weight is about the measured size but the measured mechanism is slow and presynaptic. Unmeasured and to be left at source gain: ORN-to-LN, iLN-to-iLN, ORN-to-ORN, LN(other). The [audited lobe finding](findings/2026-09-13-audited-lobe.md) applied the ranked corrections: the driven glomerulus's projection neurons now fire 92 to 216 Hz to their odor (measured 50 to 200), the first odor-evoked response at recorded strength; rest remains 6 to 8 times too active (PN 30 Hz, LN 68 Hz) and the mushroom body has no odor code yet. The [calibrated lobe finding](findings/2026-09-14-calibrated-lobe.md) adds the inhibitory prior for unclear-transmitter local neurons: rest at PN 1.6, KC 0.1, LN 3.4, MBON 2.1 Hz; own-glomerulus PNs 106 to 234 Hz to their odor; Kenyon cells 1 to 3 percent and odor-specific (9 shared of 525); settling to rest. **Declared configuration: benchmarks/olfactory-route-rest-lnprior.json.** MBON11 is silent because APL, which the proxy spikes at 36 to 77 Hz, out-inhibits its Kenyon cell input; the [APL lower-bound finding](findings/2026-09-14-apl-lower-bound.md) shows APL cannot simply be removed either (Kenyon cells then rest at 16 Hz and a quarter respond to every odor). **Next:** a graded non-spiking output for APL (Amin 2020), release scale calibrated on the Kenyon cell responder fraction and the MBON-gamma1pedc resting rate, declared before use; then conditioning. Calibration targets unchanged: no sustained activity, 5 to 10 percent Kenyon cell responders, odor-specific sets. No conditioning outcome may inform it. |
| 2 | Compare justified visual geometry and early sensory dynamics as separate hypotheses | Head registration, angular coverage and stimulus-response checks; no fit to the already inspected orientation evaluation alone. |
| 3 | Test a learned sensory association that changes a meaningful action | Distinct training/evaluation cues, frozen/unpaired controls, reset of transient activity, delayed retention, reversal and changed-condition trials; account for the gait adapter's contribution. |
| 4 | Extend coherent individual persistence. **Partly done:** the [organism persistence finding](findings/2026-09-13-organism-persistence.md) records one hash-bound file restoring brain, damping, plasticity, decoder, controller and body exactly in fresh processes. | Still needed: the full-graph brain and the body in one file (they run in separate runtime processes today) and save/resume in the live services; no learned-memory claim. |
| 5 | Extend the anatomical feedback loop | Antennal mounting and sensory transduction; body afferent interfaces; wing hinges, forces, air interaction and feedback tested by interventions. Articulation and attractive geometry alone are insufficient. |
| 6 | Improve visual presentation alongside validated mechanism changes | Blender surface/shape work and short demonstrations tied to an actual measured capability. |
| Later | Explore robotics, tools, Ergod and bounded scientific tasks | First establish learning and transfer under explicit interface and training budgets. Keep external-model assistance visible. |

The architecture remains outside inward: anatomy and physics constrain what
the organism can sense and do; neural learning develops responses within those
constraints. Learning research can progress in parallel with sensory and body
improvements rather than waiting for every appendage to be complete.

## Runtime and handoff

At this sprint's status check, the local neural observer at
`http://127.0.0.1:8767/` reported ready, paused, and no error. This sprint does
not install the candidate learning rule into that observer or change its
production defaults. Local services are left available for the user.

All experiment attempts are stored under ignored `outputs/`; source,
protocols, findings and restart decisions are recorded in the repository.
The goal remains paused after the sprint report. No further experiments,
visual-production work or integration sprints are scheduled by this checkpoint.
