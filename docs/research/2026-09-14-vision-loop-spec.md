# Vision loop spec: visual target bearing -> bilateral retinal drive

**Date:** 2026-09-14
**Module:** `flybrain/visual_target.py` (`VisualTargetField`, `MODEL =
"bearing_bilateral_retina_drive_v1"`)
**Validation:** `scripts/visual_target_validation.py` (real MaleCNS graph)

## Purpose

Wire vision into the sensorimotor loop so the brain can SEE a target (a sugar
spot at a world position) and approach it, complementing smell. This is the
visual analogue of `scripts/chemotaxis_assay.py`: there the left/right antennal
ORNs are driven by odor concentration at each side and the brain's left-right
projection-neuron difference steers the walk. Here the left vs right
photoreceptors are driven by the target's **bearing** in the visual field, so a
downstream left-right visual signal can steer the same way.

## What is mapped

- **Retina cells.** `brain.retina` (the retained R1-R6 photoreceptor node
  indices; superclass `ol_sensory`, within the ~6,091 `class == "visual"`
  cells). These are the same nodes the existing photoreceptor door
  (`flybrain/photoreceptor.py`) and probe (`flybrain/brain_probe.py`) drive.
- **Side assignment.** Per-retina-neuron `rootSide` from MaleCNS v1.0
  annotations, taken from the pinned, retina-aligned map
  `outputs/brain-setup/retina-root-sides.json` (schema field `aligned_to =
  NativeBrain.retina`). `load_retina_side_map` checks the offsets form a
  complete `0..N-1` range so the alignment is verified, not assumed. Side is
  never inferred from neuron IDs (same rule as `brain_probe.resolve_retina_sides`).
- **Pose -> bearing.** The fly's `{target_xyz, fly_pos, fly_quat}` is reduced to
  the horizontal offset from fly to target, projected onto body forward (+X) and
  left (+Y). `relative_azimuth_rad = atan2(left_component, forward_component)`,
  positive = target on the fly's LEFT. The quaternion yaw extraction is copied
  from the chemotaxis loop so the two sensory doors share one pose convention;
  the axis convention (+X forward, +Y left, positive azimuth = left) matches
  `flybrain/photoreceptor.py:ray_azimuth_deg` and `flybrain/landmark.py`.
- **Bearing -> drive.** Per-eye weights `0.5 * (1 +/- sin(azimuth))`: a target
  dead ahead splits evenly (0.5/0.5), a target fully to one side drives that eye
  alone (1.0/0.0). Every left-eye photoreceptor receives `peak_current *
  contrast * left_weight`, every right-eye one the right weight; unassigned
  retinal neurons stay at zero. `retina_current` returns a per-retina vector in
  retina order; `neuron_current` scatters it into a full-graph current vector
  (as the chemotaxis loop builds a background-length vector and adds ORN
  current), ready to add to a background and step the brain.

## Coverage (real graph, validated 2026-09-14)

| Group | Count |
| --- | --- |
| `brain.retina` photoreceptors | 3,335 |
| Left eye (`rootSide == "L"`) | 1,107 |
| Right eye (`rootSide == "R"`) | 2,228 |
| Unassigned | 0 |

These match the structural audit in
`docs/research/2026-09-13-compound-eye-calibration.md` (1,107 mapped left,
2,228 mapped right R1-R6). The left/right counts differ (a coverage/mapping
fact about the retained graph, **not** evidence a real right eye has twice the
sensors); because the drive scales per neuron by the bearing weight, the
left/right total drive still flips cleanly with target side despite the count
asymmetry (validation: left target -> stronger left eye 9826 vs 6959; right
target -> stronger right eye 19777 vs 3458; clean flip = True).

## The bearing model as a stand-in vs fuller rendered vision

`bearing_bilateral_retina_drive_v1` is a **declared stand-in**, not rendered
ommatidial vision. It has:

- no per-facet viewing ray or eye-registration (the analytic ray-vs-object path
  already exists in `flybrain/landmark_vision.py`, and even that carries
  `calibrated_eye_pose = False`);
- no acceptance-angle kernel, no phototransduction adaptation (the measured
  R1-R6 dynamics live in `flybrain/photoreceptor.py` and are not applied here);
- no angular-size, luminance-integration, occlusion, or background-contrast
  optics -- a single bearing sets a uniform per-eye current.

The intended fuller chain, and why it is not claimed here, is documented in
`docs/research/2026-09-13-compound-eye-calibration.md`: a per-cell map from
graph IDs to head-mounted lens axes (Zhao et al. 2025 eyemap kind of geometry)
is still missing for this MaleCNS individual, and the FlyGym rendered hex
readout is a renderer setting, not a MaleCNS optical measurement. Until such a
registration exists, a bearing-driven bilateral split is the minimal honest
signal that gives the loop a left/right visual cue.

## Parameters (declared, not measured)

- `peak_current` (default 12.0): drive at a full-hemifield target, in the same
  proxy current units as the chemotaxis `ODOR_DRIVE`. A magnitude choice for the
  stand-in, not a physiological measurement.
- `contrast` (default +1.0): scales magnitude and preserves sign, so a dark spot
  on a bright field can be passed as a negative contrast (the retained graph's
  outgoing retinal edge signs are inhibitory -- a graph/sign convention, per the
  calibration note).

## Boundaries

- No reward, plasticity, decoder, learning rule, or motor command runs in this
  module or the validation; the caller owns the turn, exactly as in the
  chemotaxis assay. The bearing is computed from world truth, not from rendered
  pixels, and no claim of perception or acuity follows from the drive.
- `relative_azimuth_rad` is `None` only when the target has no horizontal offset
  from the fly (directly overhead/under); a direction is never invented, and the
  weights then fall back to an even 0.5/0.5 split.
- Elevation is reported for completeness but does not modulate the left/right
  drive in this version.
