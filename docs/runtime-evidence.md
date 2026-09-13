# Local runtime evidence

Recorded September 12, 2026. This is a small compatibility and repeatability probe, not a production capacity benchmark.

The later [live-observation revision](observability.md) adds direct body/leg readings and saved-report access. It records current performance with and without live-page polling; the measurements below retain their original conditions.

## Real-time revision

The numerical controller is now compiled with Numba 0.67.0 and the observation reader caches model indices. Physics and controller updates both retain the original 0.0001-second timestep. No physics steps, sensory corrections, or gait cycles were removed to obtain the speedup. The adapted kernel is specialized to the pinned FlyGym 2.1 default controller configuration.

`scripts/runtime_probe/benchmark_optimized.py` compares upstream and optimized implementations in the same process, using a fresh seeded simulation for each 0.5-second trial. These timings exclude rendering and initial model construction. Compilation is warmed with the actual runtime input layout before the timer starts; the first such warm call in this run took 0.255 seconds.

| Control | Upstream speed | Optimized speed | Compute speedup |
| --- | ---: | ---: | ---: |
| Forward | 0.094x | 1.212x | 12.87x |
| Left | 0.090x | 1.186x | 13.14x |
| Right | 0.095x | 1.374x | 14.53x |
| Idle | 0.112x | 1.353x | 12.06x |

A repeated optimized forward trial achieved 1.437x and reproduced the prior optimized endpoint exactly. The largest upstream-versus-optimized endpoint difference across the four controls was below 2.9e-11 mm. These are short trajectories, not proof of long-horizon equivalence under every perturbation.

The focused comparison test also exercises 600 randomized observation steps, including retraction, stumbling, asymmetric drive, and negative drive. Every-step joint outputs agree within 2e-12 and adhesion flags agree exactly; final oscillator and correction states are compared as well. Cached physical observations are checked against upstream extraction. Raw benchmark data: `outputs/probe/optimized_benchmark.json`; test source: `tests/test_fast_controller.py`.

The live service targets at most real time and publishes renderer frames at up to 24 Hz; the viewer checks for new frames at up to 20 Hz. Monotonic frame IDs let the viewer skip unchanged paused images. These are configured ceilings, not measured delivered frame rates. Active wall time includes pacing and excludes paused intervals. The revised trial cap is 30 simulated seconds or 60 active wall seconds.

### Live service measurement

A separate external stopwatch check covered 5.032 wall seconds with rendering active. The simulator advanced 4.895 seconds: **0.9728x real time**, while the API reported 0.9732x. The difference was 0.0004. It published 108 frames, approximately **21.46 frames per second**, at 640x480; browser display can be lower because its polling ceiling is 20 Hz. The sampled control acknowledgement took 1.92 milliseconds. This is one short local sample, not a latency percentile or capacity guarantee.

The process used 5.109 CPU seconds during that interval, approximately one logical CPU core, and 336.7 MB resident memory. On this 32-logical-CPU machine that CPU-time ratio is approximately 3.17% of aggregate logical CPU capacity. It is not a measure of single-thread headroom on the future host. GPU utilization and VRAM allocation were not measured.

Pause kept the published frame ID unchanged; its JPEG response header matched that ID. Reset increased the ID monotonically and restored paused/idle state with zero simulated time and displacement. Raw data: `outputs/probe/live_runtime_benchmark.json`.

The refreshed browser also completed a 30-second simulated forward trial at a displayed 1.00x, showed the terminal trial state, and re-enabled controls after reset. This longer UI observation is distinct from the externally timed five-second service sample.

An additional left-turn trial was paused at 28.8 simulated seconds. Its time, displacement, and displayed image URL remained unchanged during the subsequent paused observation; reset then restored zero time and displacement. The final viewer screenshot is saved locally as `outputs/browser/fly-realtime.png`.

The environment and first-prototype measurements below are retained as historical baseline evidence. They do not describe the optimized controller's current speed.

## Environment

- Windows x64; AMD Ryzen AI Max+ 395, 32 logical CPUs.
- Python 3.12.14 in the isolated `.runtime/flygym` environment.
- FlyGym 2.1.0; MuJoCo 3.9.0.
- Native MuJoCo CPU physics stepping; MuJoCo offscreen OpenGL rendering. The specific graphics device was not inferred from hardware inventory.
- FlyGym's packaged hybrid turning controller with seed 0 and a 0.0001-second physics timestep.
- No connectome data, learned policy checkpoint, or online training loaded.

## Movement probe

Source: `scripts/runtime_probe/smoke_flygym.py`; local raw results: `outputs/probe/flygym_smoke.json`.

Each comparison starts from the same warmed-up model state. Distances below are straight-line horizontal displacement from the start, not total path length. The table summarizes the initial probe before any later profiling or backend changes.

| Control | Simulated duration | Wall duration | X displacement | Y displacement | Horizontal displacement |
| --- | ---: | ---: | ---: | ---: | ---: |
| Forward | 0.5 s | 8.90 s | +5.815 mm | +1.739 mm | 6.069 mm |
| Left | 0.5 s | 9.25 s | +2.268 mm | +4.196 mm | 4.770 mm |
| Right | 0.5 s | 8.78 s | +3.260 mm | -2.558 mm | 4.143 mm |
| Idle | 0.2 s | 3.43 s | +0.060 mm | +0.023 mm | 0.064 mm |

Two additional forward trials produced the same final coordinates as the first forward trial, with zero recorded endpoint difference. This establishes endpoint repeatability for that seed and duration. It is not a test of every possible initial condition or long-term stability.

The initial loop achieved roughly 0.054-0.059 times real time. Its elapsed time includes controller work and, in the first forward trial, rendering. It does not establish that the physics kernel or CPU is the bottleneck. The native body rendered successfully to `outputs/probe/flygym_smoke.png`.

## Small timing profile

A separate 0.1-second simulated-time sample ran 1,000 physics steps and rendered two frames in 1.03 wall seconds (0.097 times real time). Process resident memory at that sample was approximately 290 MB. Source: `outputs/probe/stage_profile.json`.

| Stage | Share of measured loop time |
| --- | ---: |
| Controller | 69.7% |
| Observation extraction | 12.4% |
| Rendering | 9.1% |
| Native physics step | 8.1% |
| Applying the action | 0.7% |

These percentages include Python call overhead. This short sample suggests the controller implementation is the first place to investigate if speed becomes a priority; it does not establish whole-machine utilization or predict a GPU backend's performance. Resident process memory is not a VRAM measurement. The browser service's more frequent rendering can change these proportions.

## Local service checks

The revised loopback service was exercised against its real FlyGym runtime:

- An initial `ready` state was published only after a real JPEG existed.
- A movement command resumed stepping; pause froze both simulation time and the JPEG hash.
- Reset restored seed 0, paused/idle state, zero simulated trial time, and zero displacement.
- Ten frame samples 180 ms apart yielded ten different JPEG hashes while moving. Frame publication is scheduled by wall time so slow simulation does not force equally slow camera updates.
- A short-limit test reached `trial_complete`, rejected resume with a reset instruction, and reset cleared completion.
- Invalid control types and disallowed Host/Origin headers returned errors. Static development files use `Cache-Control: no-store` to avoid stale control behavior after changes.

The default trial limit is 3 seconds of simulated time or 45 seconds of active wall time, whichever is reached first. Paused time does not consume the active wall-time allowance. These are local runtime checks, not an audit of a public hosting environment.

## Browser checks

The browser was exercised against the running simulator, including directional cues, pause, reset, changing rendered frames, and mobile controls at a 390-pixel viewport width. Pause kept simulation time and displacement unchanged; reset returned both readings to zero. No browser console errors or warnings were reported during these checks.

A fresh browser load reached the default 3-second simulated-time cap and displayed an explicit trial-complete message. Movement and resume controls were disabled while Reset remained available. Reset then restored paused, idle state. Local screenshots are saved under `outputs/browser`.

## Interpretation

The inputs affect actual physical locomotion. Idle allows some settling, so it differs from pausing time. Equal forward drive still produces lateral drift; "forward" is a controller cue, not a claim of perfect straight-line tracking.

This result supports an interactive local baseline for subsequent experiments. It does not establish learning, biological decision-making, whole-brain emulation, GPU performance, multiplayer capacity, or suitability for the future 8 GB VRAM Ergod host.
