# Bench reference replication

September 12, 2026, America/Chicago. Run directory timestamps use UTC and therefore begin with September 13. This is a replication of an already observed result and a check of the new evidence pipeline.

## Observation

The [reference plan](../../benchmarks/controller-reference.json) completed thirteen trials in [attempt 20260913T042006233619Z-controller-reference-c6017d770f](../../outputs/bench/20260913T042006233619Z-controller-reference-c6017d770f/report.md). The [raw analysis](../../outputs/bench/20260913T042006233619Z-controller-reference-c6017d770f/results.json) passed all sixteen Boolean technical checks. The repeated full-controller sham trajectory and four scalar outcome metrics matched exactly, and all paired pre-pulse prefixes matched exactly.

Every trial independently verified that the force target was the thorax identified by both the original FlyGym body mapping and the observation reader. Disabled corrective output remained zero, and each controller matched its corresponding shadow's target and adhesion output. These checks address execution validity; they do not identify the software ablation with a biological lesion.

The full-minus-ablated difference in push-minus-sham effects was:

| Controller seed | Maximum thorax tilt, degrees | Planar displacement, mm | Inverted duration, seconds |
| --- | ---: | ---: | ---: |
| 0 | -0.134580 | +0.003650 | 0 |
| 1 | +0.184636 | +0.005291 | 0 |
| 2 | +0.096304 | -0.002411 | 0 |

These reproduce the paired effects in the [historical finding](../controller-research.md#first-measurement-september-12-2026). Raw actuator work remains in unconverted model units; it is not metabolic energy. No trial reached the geometric inversion threshold.

The [historical comparison record](../../outputs/bench-comparisons/reference-replication.json) checked 45,127 shared numeric trial values, including sampled trajectories, and found a maximum absolute difference of **0.0**. Paired effects, correction engagement, and pre-pulse analysis also matched exactly. Wall-clock timing fields and a descriptive mass-selection label were excluded explicitly; added identity/target metadata were checked separately. The historical artifact's SHA-256 remained `4b805c770e5c3e71e6251bae613c915a43e28836492b892709d35f6d3399ba62` before and after both suites.

The [smoke attempt](../../outputs/bench/20260913T042259443991Z-controller-smoke-b2b0b95e30/report.md) completed five trials and passed all sixteen technical gates. Its seed set and 0.65-second window differ from the reference. The [cross-run comparison](../../outputs/bench-comparisons/reference-vs-smoke.json) correctly labeled those differences exploratory and made no efficacy ranking. Both attempts preserved exact submitted plan bytes and independently verified raw/resolved plan hashes.

Both runs recorded parent Git revision `7f4d5ebb7a29f727042bf4b63939506ae4853d0e` with uncommitted source fingerprints. Subsequent ledger cleanup handles structurally malformed manifests in listings and removes an unused duplicate experiment registry. Neither changes the physics loop, controller, or metric analysis; the physical runs were not repeated for that cleanup. The new bench and existing controller tests passed together (16 tests), followed by focused bench checks after cleanup. Raw runs and comparison JSON remain local under the Git-ignored `outputs` directory; this source-authored note retains the findings in version control.

## Interpretation

The fixed force schedule yields small, mixed interactions across these three initial controller seeds. It does not show a consistent advantage from this corrective output and does not establish equivalence. This experiment adds a reusable record of interventions and assumptions; it adds no connectome, neural plasticity, active inference, or learning capability.

The sham/push comparison is matched within a controller and seed. Full and ablated controllers can already have different states when the pulse arrives, because the ablation is present from trial start. Accordingly, this is a whole-trial controller-by-push interaction. It does not isolate an instantaneous response from identical pre-push states.

## Next decision

Retain this plan as the known reference. For the next controller model, specify which leg/body signals are actually available, their biological basis, and the engineering transformations between sensing and action. Choose a prediction that separates the proposed mechanism from a simpler feedback or action-agnostic comparison, then evaluate on perturbations excluded from fitting. The existing three seeds and one push schedule are insufficient to establish natural capability or generalization.

The [outside research ledger](../external-research.md) leaves visual circuits, spiking dynamics, active inference, and other controller methods available as alternatives. A framework's vocabulary does not determine its biological fidelity. Favor the mechanism whose evidence fits the intended question, revising the architecture if another approach is better supported.

The current measurements do not determine CPU/GPU headroom for an added neural model on the future 8 GB VRAM host. Resource measurement belongs to that component's adoption experiment.
