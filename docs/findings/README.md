# Findings and research decisions

Keep the observation, interpretation, and next decision separate. The bench saves measured runs; these notes explain what we think the evidence supports and how that changes the next experiment.

## Current findings

| Record | Evidence | Interpretation | Next decision |
| --- | --- | --- | --- |
| [Initial controller intervention](../controller-research.md#first-measurement-september-12-2026) | Thirteen trials; corrective-output manipulation and repeatability verified; small, mixed paired effects | This particular force schedule did not demonstrate a consistent benefit from corrective output. It does not establish equivalence or biological fidelity. | Preserve the reference and test the next model against declared alternative conditions. |
| [Bench reference replication](2026-09-12-bench-reference.md) | The modular reference reproduces the earlier paired effects and passes the technical checks | The measurement pipeline now preserves individual attempts and their assumptions. Replication does not add a learning or biological-fidelity result. | Keep the reference and declare a discriminating sensory/controller experiment. |
| [Persistent neural-to-body connection](2026-09-13-live-neural-body.md) | Full retained graph drove 101 acknowledged body steps; live pause/reset/manual takeover checks passed | A measured-wiring model can reach the physical body through an engineered adapter. This does not validate natural gait control or learning. | Trace the quiet natural-role channels and compare live heading feedback with fixed and replayed feedback. |
| [Paired neural orientation reference](2026-09-13-orientation-reference.md) | Four conditions, 900 observations each; all 3,600 input hashes match in paired replays; live feedback scored 0% within the target zone, fixed feedback 30.44% | The present feedback loop changes motion but did not achieve the declared orientation objective. Exact replay demonstrates repeatability under the same inputs. | Map cue-bearing response and motor direction independently before revising the adapter or adding learning. |
| [Independent direction calibration](2026-09-13-direction-calibration.md) | Fifteen fresh neural conditions; eight fresh physical motor trials; exact repeated responses | Motor sign is measured. Fixed BCI turn remains positive with dark retina and all canonical beacons; tonic lamina input remains on. | Investigate visual dynamics, tonic drive and selected circuit roles before adding a behavioral correction. |
| [World-frame held-out orientation](2026-09-13-world-frame-orientation.md) | Four eight-second conditions; 1,600 input hashes per condition; exact paired replay | Live enters both changed cue zones, but zero motor has better aggregate proximity because initial cues are near the starting heading. | Retain the mixed result; avoid fitting the next correction to this evaluation trace. |
| [Physical landmark arena](2026-09-13-landmark-arena.md) | Three fresh two-second conditions; all 1,200 retinal arrays independently regenerated exactly; native contact probe passed | Object geometry and actual pose drive retinal input, but substantial movement with a dark retina does not demonstrate landmark-seeking. | Preserve the physical baseline and investigate visual-response bias before adding learning. |
| [Tonic-input intervention](2026-09-13-tonic-input.md) | Twenty-four full-graph conditions; six exact repeats; all 4,800 sensory records independently checked | Current 0/6 silences downstream readouts, while current 12 sustains BCI activity in darkness. Reducing tonic input alone does not recover useful vision. | Test optical geometry and early visual dynamics separately; preserve the existing approximate baseline. |
| [Neural persistence](2026-09-13-neural-persistence.md) | Two full-graph fresh-process continuation runs; pending delayed events, suffix spikes and every final mutable-state hash match exactly | A versioned checkpoint preserves this neural computation. It does not demonstrate learned memory or body continuity. | Extend persistence to the body/controller/environment and introduce a separately justified plasticity/retention experiment. |
| [Body afferent interface](2026-09-13-body-afferents.md) | Declared leg-to-graph mapping: 2,281 of 4,012 annotated mechanosensory cells mapped from annotation fields; standing legs measured at 1.000 body weights without adhesion and 24.9 with it; no neural run | An engineering interface with cited tuning. Subtypes and peak rate are not identifiable from the data; adhesion saturates load feedback. | Declare per-channel removal/delay interventions before any full-graph injection; expose wing and haltere joints before mapping them. |
| [Organism persistence](2026-09-13-organism-persistence.md) | Two fresh-process runs: damped full graph with plasticity and decoder (100 ms + 100 ms) and a FlyGym body with controller and toy brain (400 + 200 physics steps); all state, spike and trajectory hashes match | One hash-bound file restores brain, damping, plasticity, decoder, controller and body exactly in-process. The full-graph brain and the body still live in separate runtime processes, and the live services have no save/resume. | Add a bridge-level or in-process path that puts the full-graph brain and the body in one file, then service save/resume; no learned-memory claim. |
| [Candidate conditioning](2026-09-13-conditioning.md) | Five full-graph training arms; preserved plastic parameters change a fresh-state response; frozen and weight-reset controls exactly reproduce baseline | All four plastic arms, including no teacher current, depress all 792 eligible edges to the floor. The rule fails timing/selectivity despite working parameter persistence. | Diagnose recurrent cue spread and teacher physiology before any behavioral promotion. Goal paused at the user's request. |
| [Showcase clip](2026-09-13-showcase.md) | One 30 s single-process run: full damped graph (slow-inhibition configuration), FlyGym body, odor world and body afferents; 2.52 M spikes, 2.98 percent of Kenyon cells fired at least once, fly walked 37 mm past the source; MP4 with live traces | A presentation of the calibration comparator with every input door connected in one process. Not a validated fly; no learning, no steering, sparseness below the calibration target in this non-calibration protocol. | Retain as the first embodied run; the calibration backlog is unchanged. |

Bench runs have their own `report.md`, raw trial records, and append-only notes. A new observation should cite the run ID and conditions. If an interpretation changes, add a new dated note explaining why; retain the earlier interpretation and its evidence.

## Claim discipline

- **Observed in the simulation:** a measured result under a named configuration and implementation.
- **Biological evidence:** what a cited experiment or anatomical dataset actually measured, including preparation and limits.
- **Biological hypothesis:** a proposed mapping from a simulated mechanism to the animal, with a discriminating test.
- **Engineering choice:** a useful controller, sensor approximation, reward, latent variable, adapter, or metric supplied by us.
- **Design inspiration:** an idea worth testing, with no claim that its source mechanism has transferred.

Terms such as belief, goal, curiosity, and prediction are working descriptions. Their use does not establish that a particular neural circuit performs the computation we have assigned to it. Free-energy, causal, and reinforcement-learning frameworks remain options to compare with alternatives.

For a finding, record:

1. What was tested and why, including whether the outcome was already known.
2. What the data show, with run IDs, units, conditions, and validation status.
3. What interpretation follows and which competing explanations remain.
4. What evidence would change that interpretation.
5. The next action: retain, revise, investigate, or stop a hypothesis.

A technical failure means the measurement is unavailable or invalid. It is not a failed biological hypothesis. A technically valid null or mixed result belongs in the record alongside a positive result.
