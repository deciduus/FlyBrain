# Live observation window

September 12–13, 2026. This increment makes the existing walking experiment easier to inspect and adds a reusable passive observer. It does not change the gait, physics timestep, body model, or controller actions.

## What is implemented

The viewer provides Fit/Closer image sizing, an expanded scene, live posture and six-leg readings, and links to saved benchmark reports. Closer magnifies the existing 640-by-480 renderer image; it does not add geometric detail or change the simulated camera. The scene still displays actual MuJoCo frames.

`flybrain/observations.py` resolves and validates the six model femur-tibia pitch hinges and their position/adhesion actuators at initialization. It reads joint angles and angular velocities, target angles, adhesion commands, thorax height and tilt, and existing retraction/stumbling correction state. Normal sampling is limited to 100 Hz of simulated time; reset and control/pause transitions force a fresh snapshot. Trial IDs advance on reset, while sample IDs remain monotonic throughout the process. The runtime publishes a copied snapshot through `/api/state`; the observer neither writes controls nor advances physics.

These signals are direct simulator and controller state. They are useful for checking a future sensory transform or predictor, but are not a connectome, natural sensation, learning, or a new controller. The [proprioception audit](proprioception-audit.md) identifies the biological evidence, privileged information, model-angle convention, and up-to-0.1-ms body/joint timestamp skew. The browser's short tilt history is transient; it is not a saved scientific trajectory.

`/api/bench` reads the default local bench collection through an independent five-second cache. It exposes four recent attempts with execution status, recorded/planned trial counts where known, technical check results, and research-note counts. Saved-report pages escape source content and append the latest ten notes without rewriting the original report. Unreadable results do not become passed checks. The viewer does not execute benchmark plans.

## Validation and performance

The focused Python suite passes 25 tests, including direct comparisons with the compiled model arrays, read-only sampling, reset/sample identities, snapshot isolation, saved-record failure handling, and the actual HTTP report routes. The existing controller equivalence and bench checks are included. These checks establish software behavior, not biological validity.

The live HTTP check advanced observer time from 0.27 to 0.54 to 0.82 seconds under a forward cue. Pause held sample ID and simulated time for 700 ms. Reset returned to paused/idle at zero time, advanced trial ID, and preserved a monotonic sample ID. All returned JSON was finite. Evidence: `outputs/observability/live-observer-check.json`.

The existing five-second external-stopwatch probe was run before and after the change, retaining each result separately:

| Sample | Physics progress / wall time | Published frames/s | Process CPU, one logical core | Process RSS |
| --- | ---: | ---: | ---: | ---: |
| Before, old long-lived service | 0.999x | 21.49 | 84.6% | 133.2 MiB |
| New service, live viewer open | 0.823x | 21.47 | 97.2% | 342.5 MiB |
| Same new service, browser on static report | 0.995x | 21.38 | 85.7% | 342.5 MiB |

Raw files are `outputs/observability/live-before.json`, `live-after.json`, and `live-after-no-viewer.json`. Rendering stayed enabled for all samples. Navigating to a static report removed live-page polling in the last sample. These short sequential samples suggest viewing/request workload matters; they are not a randomized observer-on/off measurement. The old process's age and resident-memory history differ, so the RSS difference cannot be assigned to this change. GPU utilization/VRAM and target-host capacity remain unmeasured. Browser-delivered frames can be fewer than published frames, with a 20 Hz polling ceiling.

The actual in-app browser was checked at 1280-by-720, 853-by-898, and 390-by-844 pixels with no document horizontal overflow. The wide layout puts controls beside the scene; the compact layout displayed a roughly 720-by-540 image, compared with the earlier approximately 447-by-337 view. Expanded mode retained Pause/Resume; Fit/Closer, Escape, and return focus worked. Forward and left cues advanced the live trial, a paused time/sample/trace snapshot remained identical on a later read, and reset began a new trace. The plot exposes a two-second simulated-time window and its degree range. The 30-second trial cap was also observed to complete and disable movement until reset. Saved reports displayed their original evidence and appended notes. No application console errors or warnings were reported. Temporary viewport overrides were reset after testing.

The viewer distinguishes three-second gaps in simulation-clock progress from gaps in published camera-frame progress. Connection failures remain separate from a paused simulation. These failure labels were source-reviewed; the browser checks above exercised normal, paused, reset, and completed states, not an injected successful-but-stale server.

## Next discriminating experiments

Use the observer contract to build a separately recorded passive-prediction experiment. Compare persistence, observation-history prediction, and action-conditioned prediction on whole held-out trials and perturbations. Declare observation transforms, temporal alignment, horizons, and training-only fitting before comparing results. A useful forecast would still require a separate intervention to establish better bodily control.

For wings, follow the [wing-control roadmap](wing-control-roadmap.md): inspect a wing-capable reference model, measure the response to controlled wingbeat asymmetry and body rotation, then evaluate stabilization. Current wings are fixed body geometry. FlyBody installation, flight performance, sensory encoding, asset terms, and any trained policy remain separate work.
