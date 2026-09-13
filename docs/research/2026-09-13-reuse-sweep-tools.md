# Reuse sweep: circuit and activity tools

**Scope.** A short, read-only inspection of the listed repositories on 13 September
2026. “Reuse” means a bounded design idea, reference, or later integration target;
it does not mean that any repository, dataset, or scientific result has been
installed, executed, or validated here. Source links are pinned to the inspected
commit where the repository exposed one.

| Tool | What is actually implemented | Fit to the brain-first work | Code terms observed | Data terms / decision |
| --- | --- | --- | --- | --- |
| [Fly-LSH](https://github.com/dataplayer12/Fly-LSH/tree/23f8975) | A single large Python module implements several *data-independent* approximate-nearest-neighbor hashes. Its FlyLSH variants create random sparse input-to-expansion projections and select a sparse code from projected activations; related variants include DenseFly and WTA-style hashes. The current source is a retrieval benchmark, not a connectome, a neural simulator, or an adaptive memory. | **Reference / small controlled comparator.** It is a clear, cheap way to test whether sparse expansion plus winner selection helps retrieval over a recorded neural-state embedding. It must sit beside the MaleCNS model, not be described as a replacement for its connectivity or a model of learned fly memory. | [MIT notice](https://github.com/dataplayer12/Fly-LSH/blob/23f8975/LICENSE). | No fly-connectome or experimental data package was identified in the repository. Adopt only the *algorithmic comparator* after fixing a seed, projection fan-in, code sparsity, and held-out retrieval measure. |
| [FlyBrainLab](https://github.com/FlyBrainLab/FlyBrainLab/tree/5dd079a) | The repository is an installation/entry point for an interactive computing environment: 3D exploration of fly data, construction of executable circuits from explored data, and interactive circuit-logic exploration. Its full system is assembled from separately named client, notebook, and model components and databases. | **Reference first.** Its strongest reusable idea is keeping circuit data, executable model configuration, and interactive inspection connected. This project already has a running whole-MaleCNS engine, so FlyBrainLab is not a replacement runtime or proof of learning. | [BSD-3-Clause notice](https://github.com/FlyBrainLab/FlyBrainLab/blob/5dd079a/LICENSE). | Its data are loaded through separate database backups and sources. Treat each selected dataset's source and terms as independent of the entry-point repository. Consider its provenance and circuit-configuration pattern only after an API-level comparison. |
| [NeuroArch](https://github.com/fruitflybrain/neuroarch/tree/e95fadf) | A Python object-graph mapping and hierarchical graph data model for experimentally obtained biological data, circuit models, and relations; it loads and composes queries over an OrientDB-backed database. It does not supply a learning rule or execute the current MaleCNS model by itself. | **Adopt a design idea, defer the stack.** Model/run provenance can be represented as linked biological evidence, model configuration, and derived result records. Copying the database deployment would add an older service dependency without advancing the current neural probe. | [BSD-3-Clause-style notice](https://github.com/fruitflybrain/neuroarch/blob/e95fadf/LICENSE.rst). | The package is a schema/query layer; loaders and external data sources determine data terms. Preserve source release IDs and hashes in this project's manifests rather than assuming a database import grants data reuse. |
| [Virtual Fly Brain (VFB)](https://github.com/VirtualFlyBrain/VFB/tree/70207e6) | The inspected repository is the original VFB server/community documentation. It describes ontology-backed queries, literature and bulk-dataset provenance, registered image stacks, and morphology-related views; it points to separate current web, Python-client, and MCP repositories. This is a knowledge/atlas system, not an adaptive circuit controller. | **Reference and later query integration.** Use it to look up anatomy, cell classes, and evidence provenance for interpreting selected MaleCNS populations. Do not import its server as the experiment engine; a later adapter should count its supplied annotations separately from neural capability. | [GPL-2.0 notice](https://github.com/VirtualFlyBrain/VFB/blob/70207e6/LICENSE). | VFB explicitly aggregates many literature and bulk sources; data/image terms are source-specific. Record the VFB term, source dataset, release, and citation for every imported annotation or image. |
| [FlyLFM](https://github.com/sophie63/FlyLFM/tree/bd25fcf) | MATLAB, notebook, and pipeline code for fly whole-brain activity-imaging experiments and analysis. The README identifies processing and analysis stages such as dF/F, point-spread-function/Kalman filtering, ICA, and stimulus-difference maps, with links to the associated experimental work. It is analysis of measured activity, not a connectome simulator or a memory mechanism. | **Reference for observational analysis; defer runtime reuse.** It can inform a later recorded-versus-model activity comparison: specify preprocessing, population mapping, and null controls before comparing traces. It cannot make current spike outputs biologically validated. | [BSD-2-Clause notice](https://github.com/sophie63/FlyLFM/blob/bd25fcf/LICENSE). | The repository carries analysis code, while the reported experiments and underlying imaging data have their own publication/repository access and reuse conditions. Do not treat the code notice as a license for experimental recordings. |

## Specific finding: Fly-LSH is a retrieval comparator, not a fly memory model

The relevant source implements random sparse projection matrices and sparse code
selection from their activations. The general FlyLSH path samples sparse projection
vectors; another path thresholds the largest projected activations, and WTA-related
classes select argmax positions over sampled activation subsets. Those operations
are compatible with a *hypothesis* about sparse expansion and winner selection, but
they do not encode the measured MaleCNS graph, synaptic plasticity, odour circuitry,
or persistent learned state. The repository's own stated target is approximate
nearest-neighbour search and it groups several hashing algorithms in one module.

A defensible experiment would compare fixed Fly-LSH-style codes with an ordinary
baseline on the same frozen recorded-state dataset, use held-out queries, and report
memory, latency, recall, code sparsity, seed, and adapter contribution. A gain would
support only the retrieval comparator in that task.

## Practical sequence

1. Keep the full MaleCNS engine and its explicit sensory/action adapters as the
   primary system.
2. Use VFB terms and provenance to select and label test populations; keep their
   evidence source with every export.
3. Reuse the NeuroArch idea of linked source, configuration, and result records in
   the existing bench manifests instead of deploying its database.
4. Add Fly-LSH only as a seed-controlled, held-out retrieval comparator if a
   recorded-state memory task is defined.
5. Use FlyLFM only when a question requires comparison to imaging-derived activity,
   with a declared mapping and preprocessing protocol.

## Primary repository evidence

- Fly-LSH: [repository summary and paper link](https://github.com/dataplayer12/Fly-LSH/tree/23f8975), [implementation module](https://github.com/dataplayer12/Fly-LSH/blob/23f8975/lshutils.py), [license](https://github.com/dataplayer12/Fly-LSH/blob/23f8975/LICENSE).
- FlyBrainLab: [repository and stated platform capabilities](https://github.com/FlyBrainLab/FlyBrainLab/tree/5dd079a), [license](https://github.com/FlyBrainLab/FlyBrainLab/blob/5dd079a/LICENSE).
- NeuroArch: [repository description](https://github.com/fruitflybrain/neuroarch/tree/e95fadf), [license](https://github.com/fruitflybrain/neuroarch/blob/e95fadf/LICENSE.rst).
- VFB: [repository scope and current-component pointers](https://github.com/VirtualFlyBrain/VFB/tree/70207e6), [license](https://github.com/VirtualFlyBrain/VFB/blob/70207e6/LICENSE).
- FlyLFM: [repository pipeline summary](https://github.com/sophie63/FlyLFM/tree/bd25fcf), [license](https://github.com/sophie63/FlyLFM/blob/bd25fcf/LICENSE).
