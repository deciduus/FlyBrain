# Anatomical activity observer: available data and implementation boundary

Status: data audited on September 13, 2026; 3D observer not implemented yet.

## Local coverage

Joining the official annotation table to the loaded graph IDs yields 139,662 finite `somaLocation` XYZ triplets among 166,700 retained neurons: 83.78% coverage. The other 27,038 neurons must remain explicitly unplaced. Missing soma locations concentrate in sensory categories; inventing positions inside the visible body would misrepresent the data.

The raw XYZ extrema are `[2468,4758,10154]` through `[93668,68996,134531]`. They lie within the published EM volume dimensions and are consistent with its raw voxel space. Confirm the annotation coordinate convention against a known skeleton before applying a physical-unit transform; bounding-box agreement alone is not a complete registration check.

`superclass` labels cover every retained neuron, supporting complete per-category spike totals. `somaNeuromere` covers 21,799 neurons (13.08%) and identifies soma territory, not the full extent of an axon or dendrite. The local graph contains connectivity and inferred retinal UV coordinates, but no neuron skeleton geometry.

## Official morphology sources

The [MaleCNS download page](https://male-cns.janelia.org/download/) provides individual neuron skeletons in EM space, including SWC coordinates in 8 nm units and precomputed skeletons in 1 nm units. Brain and VNC compartment label volumes are also available at 256 nm resolution. These geometry resources have not been imported locally. Their coordinate frames must be preserved when combined.

This is central nervous system anatomy. The FlyGym muscles, body meshes, and peripheral sensory endings are separate model components.

## First observer design

Upload the static soma coordinates once, preserving the exact graph-index mapping. Send sparse simulated spike counts for each 20 ms observation, with the same sample identifier and simulation time used by the existing activity panel. Report category totals over all 166,700 neurons and a separate total for activity without a placed soma.

Highlighting represents spikes from the approximate neural model. The anatomy comes from the reconstruction; the lighting does not represent recorded activity from the original animal. Any fading glow is a display effect and must not alter counts or controller state.

Add selected-neuron skeletons and compartment shells after coordinate registration is checked. The [behavior experiment](behavior-next.md) remains the next capability test; the observer helps inspect its circuit activity.
