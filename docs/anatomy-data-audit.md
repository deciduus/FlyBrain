# MaleCNS anatomy data boundary

The static anatomy export joins the retained graph IDs directly to the official MaleCNS v1.0 annotation table. It uses only measured `somaLocation` points and source `superclass` labels. It does not use DOOMFLY's inferred retinal UV coordinates, invent positions for missing somata, or claim a whole-body peripheral reconstruction.

The local retained graph has 166,700 neurons. Valid integer XYZ soma points are available for 139,662 neurons (83.780%); 27,038 remain unplaced. Missing positions are systematic, including nearly all source classes for VNC sensory, optic-lobe sensory, and central-brain sensory cells. Many peripheral sensory somata lie outside this CNS reconstruction, so filling these gaps with body coordinates would be scientifically misleading.

The raw soma coordinate bounds are `[2468, 4758, 10154]` through `[93668, 68996, 134531]`. They fit the published MaleCNS EM grid, but this export deliberately labels them `MaleCNS_EM_raw`, `raw_voxels`, and `registration_confirmed: false`. The official download page describes the aligned EM volume and SWC skeleton space as 8 nm isotropic. A future registered view should verify the `somaLocation` convention against an official skeleton anchor before converting or combining it with FlyGym geometry.

`superclass` is present for every retained neuron and has 27 values. It supports complete, exact spike aggregation, but it is a cell category rather than a geometric neuropil assignment. `somaNeuromere` is present for only 21,799 neurons (13.077%) and describes the soma territory rather than all regions innervated by a neuron. Precise arbor-to-neuropil views require additional official sources: the brain and VNC ROI volumes at 256 nm resolution, synapse-level ROI tables, or per-neuron skeletons. Those resources are available from the [official MaleCNS download page](https://male-cns.janelia.org/download/) but are not part of the current local graph.

The generated static assets live under `.runtime/brain/anatomy`:

- `positions.f32`: little-endian float32 raw XYZ for placed soma points.
- `placed_graph_indices.u32`: graph index for each position row.
- `body_ids.u64`: official body ID aligned to every graph index.
- `superclass_indices.u8`: source superclass index aligned to every graph index.
- `manifest.json`: category labels, counts, coordinate boundary, asset hashes, source hashes, and conservation checks.

`AnatomyObserver` accepts one native spike-count vector aligned to graph order. It returns the exact sparse active graph indices and counts, placed and unplaced totals, and spike and active-neuron totals for all 27 source superclasses. Every summary validates category and placement conservation. It keeps only the latest summary and adds no history or neural-state mutation.

An interface can upload the static point cloud once and update a sparse activity buffer for each observation. Any glow persistence, interpolation, or color scale belongs to the display and must not be described as additional neural dynamics. “Active” means a simulated spike count from the approximate MaleCNS LIF engine during the stated 20 ms observation window, not an experimentally recorded biological spike.

The dataset covers the male fly central nervous system: central brain, optic lobes, and ventral nerve cord. Peripheral nerves, body sensory endings, muscles, and full-body anatomical registration are outside the current connectome. FlyGym supplies a separate mechanical body model; combining both views requires an explicit coordinate and semantic mapping.
