# FlyBody wing-rig evidence

## Result

FlyGym's experimental FlyBody integration compiles and steps on this Windows host with the official full-size FlyBody meshes. The compiled model has three hinge degrees of freedom per wing and six position actuators. A fresh-reset 20 ms test produced the expected ordered response to neutral pitch targets and targets offset by `+0.15` and `-0.15` radians on both wings.

This is a tethered articulation result. It is not evidence that the model can fly, hover, or generate biologically correct wing forces.

The signed-off attempt is:

`outputs/wing-rig/20260913T072247Z-f9a4e9a1/`

The main records are:

- `probe.json`: 61,357 bytes, SHA-256 `f68b993527f43bbd98dc4bed3e763626c2b41eb6d1e47d66a08f22e9e79da612`
- `blender-transfer.json`: 57,275,271 bytes, SHA-256 `cf197e30e686dcb0a126aa60f3d92c8647c5b2af86b0666fc21b4229d0f8d695`
- `front-rest.png` and `top-rest.png`: the exact compiled zero-angle keyframe before stepping
- `side-rest.png`: the same keyframe in a lateral view that exposes the folded wing profile
- `front-neutral_20ms.png` and `top-neutral_20ms.png`: the neutral position targets after 200 native physics steps
- matching front/side/top images for the `+0.15` and `-0.15` radian pitch targets

Earlier attempt folders are retained as immutable diagnostic evidence. The first failed only because its validation compared the commanded negative neutral pitch with zero-angle geometry instead of comparing each excursion against the neutral-control trial; it did not reveal a FlyBody compatibility failure.

## Model and rig measured

The run used Python 3.12.14, FlyGym 2.1.0, MuJoCo 3.9.0, and NumPy 2.5.3. The model was constructed as `FlyBody`, `FlyBodyJointPreset.ALL_BIOLOGICAL`, `FlyBodyAxisOrder.YAW_ROLL_PITCH`, and `KinematicPosePreset.FLYBODY_NEUTRAL`, then attached to `TetheredWorld`. Only the six wing DOFs received actuators. Other appendage joints retained their configured passive joint properties.

The compiled model contains 68 bodies, 102 hinge joints/DOFs, 6 actuators, 85 geoms, and 85 reusable meshes. The meshes contain 817,650 vertices and 272,550 triangles.

For both wings, the compiled hinge definitions are:

| DOF | Owning-body-frame axis | Range, rad | Spring reference, rad | Stiffness | Damping | Armature | Position gain |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| yaw | `[0, 0, 1]` | `[-1.5, 1.5]` | `1.5` | `1.0` | `0.05` | `0.0001` | `300` |
| roll | `[1, 0, 0]` | `[-1.0, 1.5]` | `0.7` | `1.0` | `0.05` | `0.0001` | `200` |
| pitch | `[0, 1, 0]` | `[-1.27, 2.92]` | `-1.0` | `1.0` | `0.05` | `0.0001` | `100` |

Stiffness, damping, armature, gain, mass, inertia, actuator force, and fluid-force values above and below are preserved in the model's raw, millimeter-based unit convention. The probe does not relabel them as SI quantities.

The upstream FlyBody actuator configuration leaves position-actuator force unlimited. The probe retained that setting; it bounded the requested angles inside their configured control ranges. The left and right wing body masses are each `8e-06` in raw model units. Their diagonal inertias are respectively `[3.5806402e-06, 3.0992717e-06, 4.8137263e-07]` and `[3.5807239e-06, 3.0993424e-06, 4.8138569e-07]`.

All four wing surface geoms have `contype=0` and `conaffinity=0`, so they do not enter MuJoCo contact generation in this construction. All three 20 ms trials recorded zero contacts. The membrane uses the bundled material RGBA approximately `[0.539, 0.686, 0.800, 0.400]`; the veins/brown surface use approximately `[0.202, 0.0782, 0.0262, 1.0]`.

## Excursion result

The model timestep remained `0.0001` s. Each condition started from a keyframe reset and ran exactly 200 unmodified MuJoCo steps, or 20 ms simulated time. The reset check compares joint positions (`qpos`) bit for bit; it does not verify every simulator state array. The zero-angle keyframe renders the wings folded over the abdomen. Applying FlyBody's neutral position controls moves the wing joints toward yaw `1.5`, roll `0.7`, and pitch `-1.0`.

At 20 ms, the pitch endpoints relative to the neutral-control endpoint were:

| Wing | `+0.15` target effect, rad | `-0.15` target effect, rad | Plus-minus separation, rad |
| --- | ---: | ---: | ---: |
| left | `+0.1481491322` | `-0.1488642999` | `0.2970134321` |
| right | `+0.1481491293` | `-0.1488643371` | `0.2970134663` |

The exact-step, reset, finite-value, six-hinge, six-actuator, target-order, and nonblank-render gates all passed. Short-loop throughput ranged from about 34,900 to 38,100 native physics steps per wall second. These tiny isolated timings are setup evidence, not an application performance benchmark.

## Aerodynamics boundary

The compiled FlyBody globals set gravity to `[0, 0, -9810]` in mm/s², MuJoCo medium density to `0.00128`, viscosity to `0.000185`, and wind to zero in raw model units. MuJoCo exposes a nonzero generic `qfrc_fluid` contribution in these trials. The wing geoms themselves have zeroed explicit `geom_fluid` parameters.

The recorded fluid-load norm aggregates all 102 generalized DOFs; it does not
isolate wing lift or drag. The actuator measurement is MuJoCo's scalar output
under each hinge transmission, rather than a measured linear force. Earlier
v1 records retain their original field names. The reproducible script now emits v2
names that make these scopes explicit and calls the reset gate
`reset_qpos_is_bit_exact`. The signed-off v2 rerun reproduces the same pitch
responses with these explicit labels. Earlier saved measurements and their hashes
remain unchanged.

No blade-element model, lift model, wake interaction, aerodynamic calibration, or active flapping controller was added. Generic MuJoCo fluid loading must not be described as validated fly aerodynamics, and the rendered excursions must not be described as flight.

## Blender transfer

`blender-transfer.json` is a static rest-state transfer rather than a Blender scene. It contains:

- every compiled mesh once, keyed as `mesh-<id>`, with millimeter-space vertices, zero-based triangle faces, mesh reference position, and reference quaternion;
- each geom's name, body, reusable mesh/material reference, local transform, actual world rest transform, effective RGBA/material, contact bits, and group;
- the full body hierarchy with local/world rest transforms, mass, and diagonal inertia;
- all joint names, body ownership, anchors, axes, ranges, addresses, spring references, stiffness, damping, and armature;
- the exact upstream origin, asset revision, publication, and license-notice URLs.

The transfer is sufficient for a later focused Blender importer to reconstruct the renderable hierarchy without duplicating mesh arrays. It does not contain animation curves, skinning, muscles, aerodynamics, or a claim that Blender dynamics would match MuJoCo.

Version 2 also corrects joint-frame labels: MuJoCo's stored joint anchor and axis
are local to the body that owns the joint, not its parent. Runtime world anchors
and axes are exported separately. See the [MuJoCo joint reference](https://mujoco.readthedocs.io/en/stable/XMLreference.html#body-joint).
The first Blender pass should verify reconstruction against these MuJoCo renders
before changing geometry; mesh reference transforms and already compiled geom
transforms must not be applied twice.

## Assets, source, and attribution

FlyGym lazily downloaded the versioned `flybody_fullsize_meshes_20260623a` prefix from `https://datasets.epfl.ch/nely-public-share/flygym_assets/` into `.runtime/cache/flygym-assets/`. The 87 files total 140,210,791 bytes. The SHA-256 over each sorted relative path plus its content hash is `9eece16d1b98d0e0b44438090452eaa1fbbb3cb9ac27690ff4420e3362361279`; `probe.json` also records a SHA-256 for every individual asset.

The installed FlyGym metadata and license notice identify Apache-2.0. The integration identifies the original [TuragaLab/flybody repository](https://github.com/TuragaLab/flybody), whose checked license is also [Apache-2.0](https://github.com/TuragaLab/flybody/blob/master/LICENSE), and cites Vaxenburg et al., *Whole-body physics simulation of fruit fly locomotion*, [Nature (2025)](https://doi.org/10.1038/s41586-025-09029-4). The FlyGym project and license are at [NeLy-EPFL/flygym](https://github.com/NeLy-EPFL/flygym) and its [license notice](https://github.com/NeLy-EPFL/flygym/blob/main/LICENSE). These are retained upstream notices and provenance, not a legal conclusion about downstream use.

## Reproduce

From the project root, with the existing isolated FlyGym environment:

```powershell
& '.runtime/flygym/Scripts/python.exe' scripts/wing_rig_probe.py
```

The script sets its own FlyGym and Matplotlib cache paths under `.runtime/cache`, creates a unique output attempt, downloads the pinned public mesh prefix only when absent, writes a failure record on exceptions, and never contacts or restarts the live services on ports 8765 or 8767.
