# Body afferents: a declared leg-to-graph interface, no neural run

September 13, 2026. Backlog priority 5. Interface construction and body
measurement only; the full graph was not simulated and the live observer is
unchanged. Specification: [body afferents spec](../research/2026-09-13-body-afferents-spec.md).
Plan: [benchmarks/body-afferents.json](../../benchmarks/body-afferents.json).

## What was tested

Can the retained graph's annotated leg mechanosensory neurons be given a
body-derived current using only annotation fields plus cited physiology, and
how much of the annotated mechanosensory set does that cover?

## What the data show

Population count run: `outputs/body-afferents/20260913T194845933200Z-9b39738b/summary.json`
(graph and annotation file hashes recorded inside).

Of 4,012 candidate cells (1,454 `mechanosensory_proprioceptive` plus 2,558
`mechanosensory_tactile`), **2,281 are mapped** and **1,731 remain unmapped**.

| Population | Left front / middle / hind | Right front / middle / hind | Total | Body quantity |
| --- | --- | --- | ---: | --- |
| chordotonal (femur-tibia angle and velocity) | 23 / 80 / 93 | 13 / 83 / 100 | 392 | femur-tibia angle, hinge velocity |
| campaniform (load) | 2 / 2 / 2 | 2 / 2 / 2 | 12 | ground reaction / body weight |
| tactile (contact) | 151 / 378 / 394 | 115 / 428 / 411 | 1,877 | tibia or tarsus ground contact |

Unmapped, by reason: 1,377 cells enter through non-leg nerves (wing ADMN 589,
haltere DMetaN 435, notum PDMN 276, neck/prothoracic accessory nerves 77 and
abdominal AbN3 66, one with no nerve); 180 proprioceptive cells of subclass
`leg` via leg nerves have no organ identified; 60 leg hair-plate cells have
no joint excursion reference; one cell has no side. The front-leg
chordotonal populations are markedly smaller (23 and 13) than the middle and
hind ones (80 to 100); the annotation has 33 further T1 chordotonal cells on
the prothoracic chordotonal nerve (ProCN), which this rule does not treat as
a leg nerve. Left and right are otherwise near symmetric.

Body measurement on the runtime FlyGym model, default pose, flat ground,
2,000 physics steps after warm-up: femur-tibia angles 84.9, 58.8 and 64.4
degrees (front, middle, hind; symmetric); with adhesion off the six legs
carry load fractions 0.165, 0.140, 0.195 per side, **sum 1.000 body weights**;
with adhesion on each leg reports 4.0 to 4.2 body weights, **sum 24.9**. At
100 Hz peak the full-drive current is 21.68; a straight, still, unloaded leg
drives its chordotonal population at 20/53 of peak (37.7 Hz, current 12.62).

Tests: 13 cases in `tests/test_body_afferents.py` pass in the body
environment (one pandas-only case skipped there and run in the brain
environment); the full discovered suite is reported in the commit.

## Interpretation

This is an engineering interface with cited tuning, not a validated sensory
model. The annotation file identifies organ, nerve and side but not the
claw/club/hook subtypes, so the chordotonal current is a population mixture
weighted by published driver-line counts. Peak rate is a declared parameter.
The load channel exposes a body-model fact: FlyGym's adhesion actuators
press each stance leg into the ground with roughly four body weights, which
would saturate any load-based afferent whenever the gait adapter engages
adhesion. Load feedback and the inherited adhesion are therefore coupled and
must be tested together. Wing and haltere afferents (1,024 annotated cells)
cannot be driven until the body exposes those joints and forces.

Competing explanations not excluded: the femur-tibia angle measured from
body frames may differ from the anatomical angle Mamiya et al. manipulated
by a fixed offset; the 360 deg/s reference is a stimulus choice, not a
walking-speed measurement in this model.

## Next decision

Retain the map as the declared comparator. Before any full-graph injection,
declare a per-channel intervention (remove, delay or conflict one channel at
a time) and the neural readouts that would count as a contribution. Resolve
the ProCN question and the hair-plate reference from sources before
extending the rule. Do not tune peak rate against any neural or behavioral
outcome.