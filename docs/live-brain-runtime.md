# Live full-MaleCNS runtime

The local neural service runs the complete retained MaleCNS v1.0 graph continuously and exposes its actual sensory input, spike counts, selected descending-neuron readouts, and optional FlyGym body bridge. It starts paused on `http://127.0.0.1:8767` and does not enable learning.

## Start

The isolated runtime must already be prepared:

```powershell
& scripts/brain_runtime_setup/setup.ps1
& scripts/start_brain.ps1
```

The setup keeps source, the 1.1 GB official edge table, environment, graph, and Windows DLL under `.runtime/brain`. It verifies the pinned DOOMFLY commit and all three official MaleCNS source hashes before use. The service does not import or modify the FlyGym environment.

## What advances

The native neural timestep remains 0.1 ms. A sensory sample is held for exactly 5 ms, matching the fixed preprocessor interval. Four native calls are aggregated into one 20 ms observation. This produces a 50 Hz state/history stream and, when explicitly connected, one lease-protected 20 ms body step.

The full 166,700-neuron, 25,582,938-edge graph is present in every step. The native engine skips analytically safe subthreshold work but does not prune cells or edges. Neural state persists across observations until reset. Reset constructs a fresh `NativeBrain`, clears rate smoothing and history, restores the background stimulus, and pauses.

The supported inputs are:

- `background`: uniform luminance.
- `left` and `right`: drive R1-R6 cells carrying the exact MaleCNS `rootSide` label.
- `moving_pattern`: a moving sinusoid sampled at the inferred retinal UV coordinates.
- `beacon`: a Gaussian field in the same inferred UV plane. When a body lease is active, the next neural sample uses the heading returned by the preceding body step.
- `world_beacon`: a separately named Gaussian using world-left positive azimuth
  and image-right positive u. It preserves the original `beacon` experiment
  rather than silently changing the archived reference's input convention.
- `landmark`: finite-cylinder intersections from the [physical arena](landmark-arena.md)
  using measured full thorax pose and inferred retinal rays. Requires that arena
  and a requested body connection; heading-only replay is rejected.

The binned preview is calculated from the exact luminance vector supplied to `NativeBrain.step`. Each observation also retains the four applied 5 ms inputs with exact float32-array hashes, timing, stimulus settings, and any pulse transition. The UV projection comes from DOOMFLY's connection-derived retinal mapping. It is an inspectable display/sensory approximation, not calibrated fly optics or phototransduction.

## Neural readout and body adapter

The first readout uses the pinned repository's public visual-neuron BCI equations:

```text
turn    = clip((DNp20_R - DNp20_L) * 0.12, -6, 6)
forward = clip(sum(DNpe017) * 0.4, 0, 20)
```

Rates are exponential moving averages with a 100 ms time constant. The declared FlyGym adapter converts these ranges to two CPG amplitudes:

```text
f = forward / 20
t = turn / 6
left_CPG  = clip(f * (1 + t), 0, 1.4)
right_CPG = clip(f * (1 - t), 0, 1.4)
```

Zero readout activity produces `[0, 0]`; there is no fallback locomotion command. The natural-role comparator using DNa02, DNp09, MDN, and MN9 remains visible but does not control this bridge. Those channels were silent in the initial 100 ms retinal audit. DNp20 and DNpe017 responded, but these are measured cells inside approximate uniform LIF dynamics and the body mapping is engineered. The observed response does not validate natural walking competence.

Body control uses an explicit lease. The neural service validates the returned lease ID, connected state, and strictly increasing sequence number, then asks the body for exactly 20 ms per accepted step. The body stays paused between requests. Pausing the brain detaches the lease. A manual body pause, resume, reset, or controller action revokes the lease; the brain then stops coupling and requires a new user connection instead of silently reclaiming control. If matching detachment cannot be confirmed, state reports `lease_cleanup_uncertain` and coupling remains off.

`beacon` and `world_beacon` use the body's returned heading to update the next
sensory field. `landmark` uses its returned full pose and the shared object
geometry. The fixed `left`, `right`, `background`, and moving-pattern stimuli do
not close a body-to-brain feedback loop.

## API

`GET /api/state` returns the latest immutable snapshot. Its main fields are:

```json
{
  "status": "ready",
  "paused": true,
  "trial_id": 0,
  "sim_time_s": 0.0,
  "active_wall_s": 0.0,
  "real_time_factor": 0.0,
  "sample_id": 0,
  "observation_interval_ms": 20.0,
  "neural_step_ms": 5.0,
  "stimulus": {"type": "background", "parameters": {}},
  "last_applied_input_steps": [],
  "sensory_preview": {"width": 32, "height": 16, "values": [], "source": "retinal_luminance_binned_from_inferred_uv"},
  "activity": {"spikes_interval": 0, "active_neurons_interval": 0, "cumulative_spikes": 0, "readouts": []},
  "decoder": {"mode": "experimental_bci_adapter", "forward": 0.0, "turn": 0.0, "body_drive": [0.0, 0.0]},
  "body": {"requested": false, "connected": false, "status": "off", "sequence": 0},
  "recording": {"active": false, "run_id": null, "samples": 0, "latest_run": null},
  "resource": {"rss_mib": 0.0, "process_cpu_seconds": 0.0},
  "source": {"neurons": 166700, "edges": 25582938, "synaptic_contacts": 124177617, "learning_active": false}
}
```

`GET /api/history?limit=120` returns up to 300 compact 20 ms samples. `GET /api/info` returns setup provenance, timing, source hashes, and decoder equations. `GET /api/body-frame.jpg` proxies the actual body frame only when body connection is requested. `/runs/<run_id>/report` returns a completed recording summary.

Commands use `POST /api/action` with JSON:

```json
{"action":"resume"}
{"action":"pause"}
{"action":"reset"}
{"action":"stimulus","stimulus":{"type":"left","parameters":{"intensity":1.0}}}
{"action":"pulse","stimulus":{"type":"beacon","parameters":{"beacon_angle_rad":0.5}},"duration_ms":500}
{"action":"body_connect","enabled":true}
{"action":"recording","enabled":true}
```

Numeric values must be finite and within documented bounds; unknown fields and stimulus types are rejected. Pulse duration is 5 to 10,000 ms on the fixed 5 ms input grid. An action waiting in the bounded queue is cancelled if its request timeout elapses. An action that has already begun gets a bounded cleanup grace period and returns its completed state when possible; a cleanup timeout tells the caller to refresh state before retrying. The server binds only to loopback, checks `Host` and `Origin`, limits request and proxied-frame sizes, and uses bounded command/history/recording structures.

## Anatomical observer

The observatory joins exact graph indices to the official MaleCNS soma table.
139,662 cells have positions; 27,038 remain unplaced. The 3D panel uses measured
raw coordinates and shows simulated spike counts from the same 20 ms observation.
Source cell categories are filters, not precise neuropil boundaries. It does not
project the CNS into the separate FlyGym body. See the [data audit](anatomy-data-audit.md).

Generate the static, hashed assets in the isolated brain environment:

```powershell
.\.runtime\brain\venv\Scripts\python.exe scripts/export_anatomy.py
```

`GET /api/anatomy/manifest` describes the positions, mapping, categories, and
coverage. `GET /api/anatomy/assets/<filename>` serves only the declared static
files. `GET /api/anatomy/activity` returns exact sparse graph indices and spike
counts, category totals, placement totals, conservation checks, sample/trial IDs,
and runtime pause/step state. The service verifies that the exported graph and
annotation hashes match its loaded sources. Missing anatomy is explicitly
unavailable and does not substitute inferred positions.

The browser uploads static geometry once. Highlight persistence is a display
effect over newer simulation samples; paused, stale, or unavailable samples clear
transient highlights. Counters describe the last stated observation.

## Bounded orientation experiments

After connecting the body and resetting, `experiment_config` declares the
feedback mode (`live`, `fixed`, or `replay`) and motor mode (`normal` or `zero`).
It returns an experiment ID. Configuration is allowed only on a freshly reset,
paused model before recording starts.

```json
{"action":"experiment_config","config":{"feedback_mode":"live","motor_mode":"normal"}}
{"action":"step","observations":10,"experiment_id":"ID from configuration"}
```

Each step returns one raw `step_samples` entry per completed 20 ms observation.
The model remains paused between requests. `last_step` retains requested and
completed counts, sample IDs, and failures so a partial request can be audited.
Pause aborts the experiment and releases the body lease; Reset clears experiment
state. Manual controls remain available to stop a run, and the runner then records
the interruption. A replay supplies one finite heading per observation, with a
maximum of 1,000 headings. Its four 5 ms inputs use the same heading. Zero motor
mode records the original decoder output while applying `[0,0]` to the body.

The runner saves each condition and all action acknowledgements under a unique
`outputs/orientation-bench` directory. Run the short infrastructure protocol before
the predeclared reference:

```powershell
.\.runtime\brain\venv\Scripts\python.exe scripts/run_orientation_bench.py --plan benchmarks/orientation-smoke.json
.\.runtime\brain\venv\Scripts\python.exe scripts/run_orientation_bench.py --plan benchmarks/orientation-reference.json
```

Only one runner or manual operator should control a connected experiment at a
time. The browser can observe it without changing its inputs. These trials keep
all neural dynamics and readout parameters fixed; they do not introduce learning.

Generate a self-contained comparison page with
`scripts/render_orientation_report.py <run-directory>`. Its optional
`--metrics <path>` selects a separately derived metrics artifact while retaining
links to the raw results and attempts. The [first reference finding](findings/2026-09-13-orientation-reference.md)
documents the measured negative result and the corrected scoring convention.

## Recording and measured smoke results

Recording creates a unique folder under `outputs/brain-runs`. `manifest.json` stores source and kernel hashes plus fixed decoder equations. `samples.jsonl` records every completed 20 ms sample with all four exact applied-input hashes and stimulus transitions, readout rates, decoded drive, acknowledged body time/sequence/pose, neural/body wall time, process resource sample, and source hashes. `report.json` is written when recording stops. One run is bounded to 1,000,000 samples; ordinary minute-scale manual runs are not subject to a short trial cap.

The initial persistent unconnected check advanced 140 ms in 0.189 s active wall time, or 0.74x realtime. A subsequent 2.02-second full graph/body run recorded left retinal input for its first 1.04 seconds and right input for its remaining 0.98 seconds; the transition first appears in the 1.06-second sample. It completed 101 strict body steps in 5.60 seconds active wall time (0.36x combined realtime). The first recorded body position was `[0.55337, -0.00145, 1.15775]` mm; the final position was `[12.61923, 5.33036, 1.16341]` mm with heading `-2.00389` radians. These are actual recorded neural and MuJoCo states from the engineered adapter, not a natural-behavior benchmark or evidence of learning.
