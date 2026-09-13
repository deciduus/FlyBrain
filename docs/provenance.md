# Baseline provenance

Reviewed September 12, 2026 against the packages installed in `.runtime/flygym`.

This is the historical body-baseline record. The later retained MaleCNS
runtime is documented in [brain runtime evidence](brain-runtime-evidence.md);
the statement below about no loaded connectome applies to that earlier body
baseline, not the September 13 neural service.

The experimental `flybrain/conditioning.py` current-input wrapper adapts
DOOMFLY's `doom/native.py` at revision
`71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33`. Its MIT copyright and complete
license are retained in `third_party/DOOMFLY-LICENSE.txt`. The candidate
plasticity rule is a separately declared project hypothesis.

| Component | Version / source | What it contributes | Published license |
| --- | --- | --- | --- |
| [FlyGym](https://github.com/NeLy-EPFL/flygym) | 2.1.0 | NeuroMechFly body composition, simulation interface, and packaged controller examples | Apache-2.0 |
| [MuJoCo](https://github.com/google-deepmind/mujoco) | 3.9.0 | Native physics stepping and offscreen OpenGL rendering | Apache-2.0, with packaged third-party notices |
| NeuroMechFly body | FlyGym's default `NeuroMechFly` model | Geometry derived from an adult female fly micro-CT scan; articulated leg model | Supplied through FlyGym; retain package/model notices |
| Hybrid turning controller | `flygym_demo.complex_terrain` | Coupled oscillators, contact corrections, adhesion, and preprogrammed single-leg trajectories | Supplied through FlyGym |

The baseline imports the installed upstream implementations. A coupled-oscillator controller supplies 42 active leg degree-of-freedom targets, seven per leg. It does not reconstruct the fly's full nervous system.

The real-time revision adds `flybrain/controller.py`, a locally adapted implementation of FlyGym 2.1's `flygym_demo.complex_terrain` controller. It compiles the numerical work and caches model lookups while preserving the original timestep, equations, stepping data, and correction rules. It is specialized to the default six-leg NeuroMechFly configuration, not a general replacement for every upstream controller option. The upstream Apache-2.0 license is retained in `third_party/FlyGym-LICENSE.txt`. Numerical comparisons and performance results belong in the runtime evidence, separately from biological validity.

`PreprogrammedSteps` loads the package's `single_steps_untethered.pkl`. Its metadata refers to `data/3D_pose_alfie/clean_3d_best_ventral_best_side.csv`. This is recorded motion used as a stepping template, not a learned policy trained in this project. The probe did not audit an independent license for the original recording referenced by that metadata; review the selected motion data's provenance before commercial distribution.

The package-level license screen is not a completed audit of every downloaded mesh, motion recording, transitive dependency, or future model checkpoint. Installed package license texts remain in their distribution metadata directories. No third-party ownership or endorsement is implied by the Ergod Fly working name.

## Brain data

No brain connectome is loaded in this baseline. The possible next dataset is [MaleCNS](https://male-cns.janelia.org/download/), published under CC BY. [FlyWire v783](https://home.flywire.ai/guidelines) carries CC BY-NC 4.0 restrictions and has not been imported here.

The [official turning-controller tutorial](https://neuromechfly.org/tutorials/4d_turning_controller/) is the implementation reference. See [runtime evidence](runtime-evidence.md) for what has actually been measured locally.
