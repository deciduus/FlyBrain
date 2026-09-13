# Compound-eye calibration evidence

**Purpose.** This note defines what can be constrained before a rendered scene
is presented as input to the retained MaleCNS R1-R6 population. It separates
the optics of an adult *Drosophila* eye, the sampling coordinates in a
connectome, and the current renderer. A connectome coordinate is not an optical
axis, and a camera field of view is not a measured fly field of view.

## The useful biological constraints

The strongest immediately usable source is Zhao *et al.*'s whole-head
micro-CT eyemap. It obtains a viewing direction for each facet from matched
lens centres and photoreceptor tips, then defines an eye coordinate system,
equator, and central meridian. The study finds that ommatidial axes, local
sampling density, aspect ratio, and shear vary across the eye and that this
variation helps account for spatial variation in T4 preferred directions. That
is much stronger than placing a regular hexagonal grid across a camera image.
It is not a MaleCNS eye registration: the paper explicitly combines separate
head imaging and a female FAFB medulla mapping, so an imported eyemap must
retain both specimen and registration uncertainty.

Static optics also do not bound all usable visual detail. Intracellular,
optical, and behavioural work measured a near-dark-adapted R1-R6 acceptance
angle of 8.23 degrees in one *D. melanogaster* preparation. A later study found
that light-adapted, moving inputs can be resolved more finely than the static
sampling prediction through temporal photoreceptor dynamics and retinal
micro-movements. Those results argue against calling the eye a low-resolution
camera. They do **not** provide an arbitrary high-resolution renderer, a
universal acceptance kernel, or calibration for the present MaleCNS individual.

| Evidence | What it actually constrains | Reusable material and terms | Preparation and boundary |
| --- | --- | --- | --- |
| [Zhao et al., 2025, *Eye structure shapes neuron function in Drosophila motion vision*](https://doi.org/10.1038/s41586-025-09276-5) | Per-facet directions, eye axes, non-uniform visual sampling, and a route from facet geometry to visual columns. | [Whole-head micro-CT/confocal eyemap data](https://doi.org/10.25378/janelia.29111339.v1), CC BY 4.0; [analysis code](https://github.com/reiserlab/eyemap_T4). Pin the dataset release and code commit. | The eye image and FAFB mapping are from different flies; the medulla reference is female FAFB. It is a geometric reference, not MaleCNS-native optical metadata. |
| [Gonzalez-Bellido, Wardill & Juusola, 2011](https://doi.org/10.1073/pnas.1014438108) | In-vivo R1-R6 acceptance angle (8.23 degrees in its near-dark-adapted assay), plus the sensitivity–resolution tradeoff. | Article and its cited EM/recording methods are evidence, not a ready renderer or a released calibration asset. | Species is *D. melanogaster*; this value is preparation and adaptation dependent. Do not turn it into a global field of view or use it to infer facet axes. |
| [Juusola et al., 2017, *Microsaccadic sampling of moving image information provides Drosophila hyperacute vision*](https://doi.org/10.7554/eLife.26117) | Why spatial sampling, acceptance angle, phototransduction dynamics, and self-motion must be assessed together for moving stimuli. | Paper, recordings, and behavioural paradigm are validation references; no drop-in MaleCNS encoder follows from them. | Its proposed dynamic resolution concerns light-adapted moving stimulation and a particular assay. It does not calibrate a static scene projection. |
| [Nern et al., 2025, *Connectome-driven neural inventory of a complete visual system*](https://doi.org/10.1038/s41586-025-08746-0) | Male visual-system cell inventory and optic-lobe connectivity labels that can identify downstream targets. | [Supplementary analysis code](https://github.com/reiserlab/male-drosophila-visual-system-connectome-code) is GPL-3.0; inspect the exact data release terms separately. | Male anatomical/connectivity reference; it supplies no facet axes, lens optics, or photoreceptor transfer function. |
| [MaleCNS v1.0 download](https://male-cns.janelia.org/download/) | Pinned male graph IDs, annotations, and EM coordinate frame for the neural target. | Official release data are CC BY; retain release/version/hash and attribution. | Its EM coordinates are not head-centred optical axes. A rigid eye-to-body registration is still missing. |
| [NeuroMechFly v2](https://doi.org/10.1038/s41592-024-02497-y) and [FlyGym](https://github.com/NeLy-EPFL/flygym) | A practical scene renderer, head/eye camera mounts, fisheye transform, and hexagonal readout implementation. | FlyGym code is Apache-2.0. Its packaged model assets and scenes need their own provenance records. | This is a simulator configuration and an engineering baseline, not a MaleCNS optical measurement. |

## What the current stack contains

The installed FlyGym configuration renders each eye through a camera, uses a
721-site hexagonal readout and a configured vertical field of view of 157
degrees, then applies a fisheye correction. Those are exact values in
[`vision.yaml`](../../.runtime/flygym/Lib/site-packages/flygym/assets/model/neuromechfly/vision.yaml),
but they are source-defined renderer settings, not measurements to report as
adult-fly physiology. `Retina.raw_image_to_hex_pxls` averages a rendered image
over its hex map; it is not a calibrated phototransduction, adaptation, or
acceptance-angle model. The current FlyMimic composition itself warns that this
Retina is calibrated for FlyGym's own eye placement and that its ommatidia
readouts on that body are approximate.

The pinned brain input is a different representation again. Its R1-R6 nodes
have inferred normalized UV positions made through local retinal-to-lamina
contact mapping, rather than physical facet rays. The structural audit counted
1,107 mapped left and 2,228 mapped right R1-R6 cells, compared with 1,112 and
2,265 respectively in the source inventory. Its inferred hex-column grouping
has 300 left and 525 right columns. These are **coverage and mapping facts**:
they do not show that a biological right eye has twice the sensors, field of
view, or acuity. The graph's outgoing retinal edge signs are inhibitory; that
is a retained graph/sign convention, not a measurement of optics or light
response.

The saved [`retina-root-sides.json`](../../outputs/brain-setup/retina-root-sides.json)
traces side labels for the 3,335 mapped runtime inputs, but it does not contain
facet axes or a source-to-facet correspondence. The current
[visual-interface audit](../../outputs/visual-interface-audit/20260913T082755927443Z/audit.json)
records the exact 42 source R1-R6 body IDs outside that input selection. The
counts alone do not explain why they are absent. A calibration artifact must
retain those IDs and a per-ID exclusion reason rather than hiding the partial
projection.

MaleCNS and the 2025 male visual inventory can constrain which R1-R6 and visual
pathway cells are represented. They do not presently supply a per-cell mapping
from those graph IDs to a head-mounted lens axis. The Zhao eyemap offers the
right *kind* of source geometry, but its specimen, coordinate frame, sex/data
lineage, and column correspondence must remain explicit rather than being
silently copied into MaleCNS.

## Acquired reference and reuse boundary

The official Figshare release is a CC BY 4.0 whole-head µCT/confocal dataset,
which permits commercial reuse with attribution and the license terms. Its four
published files total 6,439,185,102 bytes; the smallest is a 642,959,529-byte
archive and the largest is a 4,377,161,939-byte microscopy file. They are raw
imaging inputs, not compact calibration arrays, so none were downloaded.

The public accompanying analysis repository has a distinct GPL-3.0 license.
At pinned commit `99d2a43123db636cedb55af9ff31a59657e7d17e`, it contains compact
derived coordinates and the R processing script used to create its eyemap. The
local, reproducible fetcher
[`scripts/fetch_eye_reference.py`](../../scripts/fetch_eye_reference.py)
acquired the following under
[`eyemap-t4-99d2a43123db`](../../.runtime/eye-reference/eyemap-t4-99d2a43123db/):

| Acquired item | Bytes | Calibration use | Reuse status |
| --- | ---: | --- | --- |
| `eyemap.RData` | 182,218 | Derived unit vectors and lens/medulla correspondence produced by the source script. | Repository GPL-3.0; it is not separately relicensed data. |
| `microCT-20240701.RData` | 310,361 | The selected whole-head lens/cone coordinate source. | Repository GPL-3.0; source specimen metadata stays attached. |
| `lens.csv` and `cone.csv` | 82,071 and 84,009 | Small numerical position tables for independent inspection. | Repository GPL-3.0. |
| `proc_eyemap.R`, `README.md`, and `LICENSE` | 16,098, 966, and 35,149 | Reproduction procedure and exact repository terms. | GPL-3.0. |

[`manifest.json`](../../.runtime/eye-reference/eyemap-t4-99d2a43123db/manifest.json)
pins every download URL, byte count, SHA-256, commit, source terms, and the
unfetched Figshare file list. It records the commercial-reuse distinction: CC
BY 4.0 for the raw Figshare release; GPL-3.0 for the repository material, with
its conditions when conveying covered work. The repository tree does not state
a separate data license for its derived `.RData` files. This acquisition is a
reference archive only: it makes no MaleCNS neuron-to-facet mapping, rigid
head/body registration, or optical-model claim.

The source `proc_eyemap.R` loads `20240701.RData`, preserves its supplied
`i_match` correspondence and `ucl_rot_sm` unit-vector construction, then saves
the resulting `eyemap.RData`. The lens and cone CSV row numbers are not a
direct pairing. Any later importer must read the supplied RData correspondence
or an audited export of it; it must not substitute nearest-coordinate pairing.

## A calibration adapter that can be implemented and audited

### Acquired geometry, independently inspected

The [numerical export and manifest](../../outputs/eye-reference-inspection/20260913T0843241730699Z/manifest.json)
now preserve the stored arrays from both RData workspaces without executing
the R analysis code. The isolated reader was `rdata 1.0.0`; it did not change
the neural or body runtime dependencies. The export contains 76 numeric/label
arrays, loadable without pickle, with source hashes and object/shape records.

The source specimen has 1,709 facets: 857 left and 852 right. Its supplied
`i_match` is a complete 1-based cone-to-lens permutation. Reconstructing the
stored raw directions as `unit(lens[i_match] - cone)` agrees to a maximum
absolute error of `2.22e-16`. The eye masks agree through that correspondence;
the raw, rotated and smoothed directions have unit norms to floating-point
precision. Source lens/cone positions retain micrometre units under the
source's transforms. These are derived optical directions for that specimen,
not a head registration for the current physical fly.

The separate eyemap contains 778 unique correspondences between right-eye lens
row positions and source Mi1 row positions, out of 852 right-eye candidates.
Its 39 auxiliary regression points are explicitly not measured facets. These
row positions are not MaleCNS root IDs. The remaining work is correspondence,
frame registration, acceptance and temporal response; the current live retinal
projection has not been replaced by this export. Repository-derived data terms
remain distinct from the CC BY raw-volume release described above.

### Proposed interface

Use a versioned **eye-boundary adapter** between a physical scene and existing
R1-R6 nodes. It changes no MaleCNS edge, LIF parameter, lamina current, or
downstream decoder. It produces a declared luminance vector plus the metadata
needed to reproduce it.

```text
scene radiance and body/head pose
  -> facet axes in a declared head frame
  -> per-facet acceptance kernel and temporal state
  -> source-to-graph R1-R6 correspondence / explicit missingness
  -> existing R1-R6 input vector and recorded hashes
```

Every adapter artifact should carry these fields:

| Field | Example use | Status vocabulary |
| --- | --- | --- |
| `geometry_source` | DOI/release, specimen metadata, coordinate conventions, source hash | `measured`, `derived`, or `assumed` |
| `facet_axis` and `axis_frame` | Unit ray and the fixed transform into head/body coordinates | `measured` only when imported from an eyemap; otherwise `derived` |
| `acceptance_kernel` | Angular response function, adaptation state, and fitted parameters | `measured` only for the source assay; `assumed` for a transfer to this model |
| `graph_mapping` | Facet/column to exact MaleCNS IDs, one-to-many weights, unmapped IDs, and coverage by side | `derived` with validation counts |
| `spectral_and_intensity_transform` | Scene channels, luminance units, clipping, and receptor drive transform | `assumed` until a source-specific fit is recorded |
| `confidence` | Per-facet or per-cell quality flags, source specimen match, and any registration residual | `high`, `moderate`, `low`, or `unavailable`, with a reason |

The first implementation should import the public µCT rays unchanged, preserve
their original eye frame, and use a separately versioned rigid transform to the
simulated head. It should reject or flag unmatched graph cells instead of
duplicating one side's rays to fill the other. A nearest-column map can be a
provisional derived correspondence only when it records distances, tie rules,
and coverage. An unmeasured acceptance kernel should begin as an explicit
assumption and be tested on calibration stimuli; it must not borrow the
near-dark 8.23-degree measurement as a universal value.

Until that artifact exists, the honest live label is **“inferred retinal
coordinates; optical calibration unavailable.”** The existing UV projection is
adequate for controlled synthetic-input experiments, but it cannot support a
claim about natural field of view, facet alignment, absolute spatial detail,
or left–right eye equivalence.

## Measurements that decide whether the adapter improves fidelity

1. **Geometry coverage.** Report source facets, mapped graph IDs, unmatched IDs,
   many-to-one mappings, and left/right coverage independently. Confirm that a
   scene ray converted to the head frame remains stable under a known body pose.
2. **Static sampling.** Use fixed bars, point targets, and rotations at known
   angular bearings. Record the facet response map before neural dynamics. A
   pass shows projection consistency, not biological acuity.
3. **Temporal response.** Predeclare step, contrast, and moving-edge stimuli;
   compare the assumed temporal/acceptance transform against recorded R1-R6
   and retained visual-population responses. Keep static and moving conditions
   separate because the microsaccade evidence makes them non-interchangeable.
4. **Pathway validation.** On held-out moving stimuli, measure named retained
   optic-lobe populations before the fixed BCI and the engineered gait adapter.
   Any motor result then has a sensor, neural, and adapter ledger.

No default should change from these sources alone. A source-backed eye adapter
would narrow a major boundary uncertainty; it would still leave the present
uniform LIF dynamics, tonic lamina hypothesis, and engineered brain-to-body
mapping as separate assumptions to test.
