# Taste route: sugar GRNs to MN9 against Shiu et al. 2024

September 13, 2026. First use of the fly's gustatory door as a validation
target. Shiu et al. 2024 (*Nature* 634:210,
[10.1038/s41586-024-07763-9](https://doi.org/10.1038/s41586-024-07763-9),
PMC11446845, full text read through PubMed Central) activated labellar
sugar-sensing GRNs of the left hemisphere with Poisson input at 10 to 200 Hz
for 30 trials of 1,000 ms in a FlyWire leaky integrate-and-fire model and
reported: 45 neurons activated at 10 Hz and 455 at 200 Hz; proboscis motor
neuron MN9 fired in 100 percent of simulations at 100 Hz sugar and in 1 of
100 shuffled-weight networks; 47 neurons predicted sugar-responsive and
sufficient for feeding initiation; adding bitter GRN activity inhibited MN6
and MN9; unilateral GRN activation drove the contralateral MN9 more strongly.
Our retained graph is the same model class with MaleCNS edges, so this is
the closest published whole-brain result we can compare against. Plan:
[benchmarks/taste-route.json](../../benchmarks/taste-route.json), declared
before the run. Probe: [scripts/probe_taste_route.py](../../scripts/probe_taste_route.py).
No learning rule, body, encoder or observer participated.

Run: [20260913T214921217464Z-b821ecbe](../../outputs/taste-route/20260913T214921217464Z-b821ecbe/run.json),
complete, 156 s, all provenance hashes unchanged.

## Cell selection by annotation rule

MaleCNS annotations carry no Gr64f, Gr5a or Gr66a field. The 1,428
`class == gustatory` cells have `receptorType` only on leg cells
(putative_ppk23, putative_ppk25, putative_IR52b); `somaSide` is empty for
all of them; laterality is in `rootSide`. Labellar cells carry `type`
labels LB1a to LB4b. The MaleCNS taste-connectome preprint (Tastekin et al.
2025, bioRxiv [10.1101/2025.08.25.671814](https://doi.org/10.1101/2025.08.25.671814),
v2, **preprint, not peer reviewed**, HTML full text fetched) matches LB3b-c
to Gr64f-GAL4 (sugar; also Ir56b-GAL4) and proposes LB1a-d as bitter,
matched to Gr33a-GAL4. Gr33a marks bitter GRNs, but the match is to Gr33a,
not to Gr66a, so the bitter set is an annotation-level proxy for Shiu's
Gr66a set, not the same population by definition. Engert et al. 2022
(*eLife* 11:e78110, [10.7554/eLife.78110](https://doi.org/10.7554/eLife.78110))
gives the FAFB modality groups (groups 1 to 2 bitter, group 4 sugar) but
does not use the LB nomenclature.

Rule used: `class == gustatory`, `subclass == labellar bristle`,
`type in {LB3b, LB3c}` (sugar) or `type in {LB1a, LB1b, LB1c, LB1d}`
(bitter), `rootSide == L` (Shiu drove the left hemisphere). Counts in the
retained graph: sugar 17 left, 17 right (LB3b 5 + LB3c 12 on the left);
bitter 19 left, 19 right (LB1a 6, LB1b 3, LB1c 9, LB1d 1). MN9 is present:
bodyId 10331 (somaSide L) and 16949 (somaSide R). Contralateral to the
driven side is MN9_R.

## Protocol

500 ms silence, 1,000 ms drive, 1,500 ms after; whole-graph spikes counted
per 5 ms bin; "activated" means at least one spike during the 1,000 ms drive,
driven cells excluded. Constant current replaces Shiu's Poisson input: the
current for each target rate is the exact inverse of the isolated-cell
relation (10 Hz: 7.05 units, 50 Hz: 11.88, 100 Hz: 21.68, 200 Hz: 53.58),
so a driven cell fires regularly at that rate only when it receives nothing
else; recurrent input and, in the calibrated model, adaptation move the
realised rate. One deterministic trial per condition, so Shiu's
trial-fraction statistic has no equivalent here; spike counts are reported.
Two models on the same fresh graph per condition: **calibrated**, the
declared configuration (measured antennal-lobe values, universal adaptation
tau 1,400 ms b 0.5, gap coupling, 54 percent slow inhibition on projection
neurons) stepped through `Damping.step_with_current`; **native**, the source
model unchanged (0.275 mV per synapse, no adaptation) stepped through
`flybrain.conditioning.step_with_current`.

## Results

Activated counts are neurons other than the driven GRNs with at least one
spike during the drive; Shiu's figures are for comparison only, as the
paper defines activation over 30 Poisson trials.

| Model | Condition | Realised GRN rate (Hz) | Activated neurons | Shiu | MN9_L / MN9_R spikes in drive | Whole-graph spikes in drive | Sustained 1 s after offset |
| --- | --- | ---: | ---: | ---: | --- | ---: | --- |
| calibrated | silence | 0 | 0 | | 0 / 0 | 0 | no |
| calibrated | sugar 10 Hz | 1.0 | 37 | 45 | 0 / 0 | 56 | no |
| calibrated | sugar 50 Hz | 16.0 | 9,944 | | 24 / 5 | 72,320 | no |
| calibrated | sugar 100 Hz | 42.7 | 8,700 | (MN9 in 100%) | 20 / 4 | 60,430 | no |
| calibrated | sugar 200 Hz | 113.4 | 12,147 | 455 | 17 / 3 | 71,782 | no |
| calibrated | bitter 10 Hz | 18.1 | 9,198 | | 0 / 0 | 56,382 | no |
| calibrated | bitter 50 Hz | 25.7 | 9,403 | | 65 / 0 | 73,960 | no |
| calibrated | bitter 100 Hz | 47.6 | 8,389 | | 0 / 0 | 52,558 | no |
| calibrated | bitter 200 Hz | 121.4 | 9,323 | | 0 / 0 | 65,013 | no |
| calibrated | sugar 100 + bitter 100 | 45.3 | 8,689 | MN9 inhibited | 1 / 0 | 55,572 | no |
| native | silence | 0 | 0 | | 0 / 0 | 0 | no |
| native | sugar 10 Hz | 10.8 | 8,754 | 45 | 1 / 0 | 134,160 | yes |
| native | sugar 50 Hz | 45.1 | 8,827 | | 67 / 18 | 172,871 | yes |
| native | sugar 100 Hz | 89.9 | 18,272 | (MN9 in 100%) | 56 / 7 | 1,031,452 | yes |
| native | sugar 200 Hz | 198.6 | 17,640 | 455 | 99 / 16 | 1,149,759 | yes |
| native | bitter 10 Hz | 69.8 | 18,017 | | 0 / 0 | 964,595 | yes |
| native | bitter 50 Hz | 95.9 | 17,571 | | 1 / 0 | 1,065,617 | yes |
| native | bitter 100 Hz | 131.1 | 17,584 | | 3 / 0 | 1,077,961 | yes |
| native | bitter 200 Hz | 214.7 | 18,082 | | 2 / 0 | 1,073,511 | yes |
| native | sugar 100 + bitter 100 | 111.8 | 17,771 | MN9 inhibited | 4 / 0 | 1,074,094 | yes |

Time course, calibrated sugar 100 Hz: the graph exceeds 100 spikes per 5 ms
bin from 545 ms (45 ms after onset), peaks at 1,344 spikes per bin, and
falls below that level at 1,245 ms, before the drive ends; MN9_L spikes
occupy 22 bins between 550 and 730 ms. Native sugar 100 Hz: above 100
spikes per bin from 545 ms to the end of the run, about 120,000 spikes per
100 ms throughout, with 16,104 neurons still active a second after offset.
The most active non-driven cells in the native run are APL, DPM and MBONs
(around 300 spikes each in 1 s); in the calibrated run at 100 Hz they are
DNg33, ExR6, GLNO and PEN_a (90 to 134 spikes). At calibrated 10 Hz the 37
activated cells are gustatory-neuropil (GNG) types with 1 to 2 spikes each.

## What this shows

- **The native model does not reproduce Shiu's regime on this graph.** The
  17 left sugar GRNs at any rate, including 10 Hz where the realised rate is
  10.8 Hz, recruit 8,754 to 18,272 neurons and leave the graph firing
  indefinitely; Shiu's 10 Hz recruits 45 and 200 Hz recruits 455. This is
  the same global ignition seen through the olfactory door
  ([cue ignition](2026-09-13-cue-ignition.md), [olfactory route](2026-09-13-olfactory-route.md)),
  now from the gustatory door with a set of 17 cells. Whether the
  difference comes from MaleCNS versus FlyWire wiring, from the retained
  subgraph, from constant versus Poisson drive, or from the kernel is not
  separated by this run.
- **The calibrated model settles but still ignites a large state.** Every
  driven condition above 10 Hz recruits 8,400 to 12,100 neurons for about
  700 ms and then falls silent before the drive ends, with nothing active a
  second after offset. Universal adaptation and slow inhibition, fitted in
  the antennal lobe, end the state; they do not make the taste circuit
  sparse. Only at 10 Hz sugar, where adaptation holds the driven cells to
  1 Hz, is the count (37, all GNG types) within a factor of 1.2 of Shiu's
  45; that agreement is at an input that barely fires.
- **MN9 fires, on the wrong side, inside the ignited state.** MN9 spikes in
  both models with sugar drive at 50 Hz and above, and MN9 is silent under
  bitter alone at 100 and 200 Hz, both consistent in direction with Shiu.
  But the ipsilateral MN9_L fires 4 to 6 times more than the contralateral
  MN9_R, the reverse of Shiu's report; MN9 spikes do not rise monotonically
  with rate in the calibrated model (24, 20, 17); and bitter alone at 50 Hz
  drives MN9_L to 65 spikes in the calibrated model, higher than any sugar
  condition. In an 8,000-neuron ignition MN9 firing cannot be attributed to
  the sugar pathway.
- **Coactivation reduces MN9.** Sugar 100 + bitter 100 gives 1 / 0 spikes
  (calibrated) and 4 / 0 (native) against 20 / 4 and 56 / 7 for sugar
  alone. The direction matches Shiu; the reason is not established, since
  the bitter set's own drive changes the ignited state rather than acting
  on a sparse sugar pathway.

## Interpretation

Observed in the simulation: the gustatory door gives the same diagnosis
as the olfactory door. The source model with MaleCNS edges is not in the
regime Shiu reports, and the calibration that produced a graded olfactory
code does not transfer to the subesophageal circuit because its measured
constants belong to the antennal lobe. The sugar-to-MN9 transformation is
therefore not validated on this graph. The two agreements with Shiu (MN9
active under sugar, reduced with bitter) occur inside a graph-wide state
and are not evidence for the pathway.

Competing explanations not separated here: FlyWire versus MaleCNS
connectivity in the SEZ; the annotation-level sugar and bitter sets not
matching Shiu's morphology-and-connectivity clusters; constant versus
Poisson drive (regular firing synchronises the 17 inputs); and the
retained subgraph's weight threshold.

## What would change it

A Shiu-style run with Poisson input on the same sets; a run on the
MaleCNS graph in Shiu's own Brian2 code (their code is MIT, the FlyWire
data is CC BY-NC) to separate wiring from kernel; and an SEZ-specific
inhibition measurement to replace the antennal-lobe constants applied
universally.

## Next action

Retain the probe as the taste validation target. Do not tune anything to
these outcomes. The calibration backlog gains one row: the graded regime is
local to the antennal lobe; the next measured mechanism must be tested on
both doors.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe scripts/probe_taste_route.py --plan benchmarks/taste-route.json
```
