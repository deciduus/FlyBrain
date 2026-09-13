# FlyBrain sprint checkpoint

September 13, 2026. **Goal paused at the user's request.** This file records
the current sprint and the work to consider when the user resumes it. None of
the three levels of the [organism objective](organism-goal.md) is complete.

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
- The [eye geometry inspection](research/2026-09-13-compound-eye-calibration.md)
  extracted measured facet/ray data for comparison. Registration to this head,
  transduction and reuse terms still need resolution before a runtime replacement.
- The current sprint adds a source-led candidate conditioning mask, explicit
  neural-current input, bounded synaptic plasticity, parameter persistence,
  and a frozen experiment with neural and timing controls. Its evidence and
  limitations are recorded in the [conditioning finding](findings/2026-09-13-conditioning.md).

**Sprint outcome:** the candidate rule and saved parameters work mechanically,
but this attempt does not establish selective learning. Forward, backward,
unpaired and no-teacher-current conditions all depress all 792 selected edges
to the same floor. The teaching neuron fires without scheduled teaching input.
Frozen-weight and fresh-weight-reset controls reproduce baseline responses
exactly. Across the two runtime environments, 119 distinct tests pass.
The final independent data audit passes 176 checks. The implementation is
checkpointed locally in commit `00920f9`; the accompanying findings, audit and
pause/backlog records are saved in the following local documentation checkpoint.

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
| 1 | Diagnose the conditioning result and its negative controls before connecting learning to behavior | Account for endogenous teacher activity, cue population spread, saturation and timing specificity; keep current attempt as a fixed comparator. Any new physiological mechanism or calibration protocol must be declared before its evaluation. |
| 2 | Compare justified visual geometry and early sensory dynamics as separate hypotheses | Head registration, angular coverage and stimulus-response checks; no fit to the already inspected orientation evaluation alone. |
| 3 | Test a learned sensory association that changes a meaningful action | Distinct training/evaluation cues, frozen/unpaired controls, reset of transient activity, delayed retention, reversal and changed-condition trials; account for the gait adapter's contribution. |
| 4 | Extend coherent individual persistence | Brain, plastic parameters, decoder, sensory adaptation, body and world resume together in a fresh process with matching continuation. |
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
