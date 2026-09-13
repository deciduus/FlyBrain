# Candidate conditioning: parameter persistence without selective learning

September 13, 2026. Isolated whole-graph neural experiment; the live body and
observer remain unchanged. This is a completed experimental attempt, not a
completed learning milestone.

## Question and frozen protocol

Can an explicitly supplied, anatomically restricted plasticity rule produce
a cue-specific change that depends on the order of cue and teaching input,
and persists when transient neural activity is cleared?

The [source-led specification](../research/2026-09-13-conditioning-spec.md)
uses Hige et al. (2015) to motivate a candidate KC-to-MBON depression mechanism.
The rule is an engineering hypothesis; anatomy does not identify an exact
synaptic compartment or supply calibrated physiology.

The [anatomical inspection](../../outputs/conditioning-circuit/20260913T085447619968Z-ee317956/manifest.json)
found 1,555 positive ipsilateral `KCg* → MBON11` edges across both sides. This
experiment selected the 792 left-side edges targeting source ID 10704 and
used the observed spikes of left PPL101, source ID 11900, as a candidate gate.
All other graph weights were held fixed.

The [protocol](../../benchmarks/conditioning-probe.json) and exact input
identities were saved before outcomes. From the sorted left-side pool, seed 0
selected 32 directly stimulated cells for cue A and 32 different cells for B.
C reused 16 A cells plus 16 previously unused cells. These unilateral cues are
a new declared partition, separate from the earlier bilateral inspection cues.
They are synthetic neural currents, not encoded odors or visual stimuli.

- One eight-second training trial per condition; no parameter search.
- A one-second cue at current 30; four 20-ms teaching-current pulses at 30.
  In the forward condition, pulses start 0.2, 0.7, 1.2 and 1.7 seconds after
  cue onset: two overlap the cue and two follow it. The pulse duration is an
  explicit departure from the physiology protocol.
- Candidate eligibility trace: decay over 500 ms, then add observed presynaptic
  spike counts; observed PPL101 spikes gate multiplicative depression with
  eta 0.003 and a floor of 10% of the original weight. These parameters are
  supplied model choices. Updates use five-ms spike counts, not exact within-bin
  spike ordering or calibrated dopamine chemistry.
- Forward, frozen, backward, unpaired and no-teacher-current arms. All arms
  start from a fresh baseline brain. Backward places the cue 500 ms after the
  last teaching pulse; unpaired places teaching pulses at least three seconds
  after cue offset.
- Each post-training cue test creates a fresh NativeBrain, imports only saved
  plastic state, clears eligibility traces and disables plasticity. It delivers
  200 ms darkness, 1,000 ms cue and 200 ms darkness. The MBON response below
  includes the cue and following 200 ms. A final fresh-weight reset tests all
  cues again. No action adapter participates.

## Evidence

Run: [20260913T090251291425Z-947341b7](../../outputs/conditioning-probe/20260913T090251291425Z-947341b7/run.json).
Raw neural counts, exact current vectors, input schedules, every eligible
weight and trace after each update, saved parameter states, and source hashes
are retained beside it. Full per-neuron counts are hashed in every five-ms bin;
selected cell counts and whole-graph per-neuron totals are saved numerically.

The custom current interface first matched the pinned native engine on the
full 166,700-neuron graph for 12 changing five-ms inputs: all spike counts,
clocks and downstream dynamic arrays matched, covering 37,523 spikes. Its
bypassed retinal filter remains deliberately untouched.

| Condition | Changed edges | Teaching-neuron spikes during 8 s training | Fresh-state test A / B / C |
| --- | ---: | ---: | --- |
| Baseline, no training | 0 | Not applicable | 395 / 390 / 388 |
| Forward | 792 | 2,622 | 350 / 359 / 359 |
| Frozen | 0 | 2,620 | 395 / 390 / 388 |
| Backward | 792 | 1,961 | 350 / 359 / 359 |
| Unpaired | 792 | 2,619 | 350 / 359 / 359 |
| No teacher current | 792 | 2,621 | 350 / 359 / 359 |
| Fresh weight reset | 0 | Not applicable | 395 / 390 / 388 |

Every plastic arm depressed **all 792 eligible edges to the supplied 10% floor**.
The response decreases were 45, 31 and 29 spikes for A, B and C respectively;
their different initial responses do not establish cue specificity. No teacher
current still produced 2,621 spikes in the candidate teacher neuron through the
rest of the active graph. Scheduled stimulation therefore did not control the
learning signal as intended in this model configuration.

All five technical checks passed: frozen weights unchanged, frozen full-count
records match baseline, fresh-weight reset full-count records match baseline,
all noneligible weights unchanged, and source hashes unchanged. No outcome-based
adjustment of inputs or learning parameters was made within this attempt.

The final [independent raw-data audit](../../outputs/conditioning-probe/20260913T090251291425Z-947341b7/audit-20260913T091635261911Z.json)
passed **176 checks**, including replay of every recorded weight and eligibility
update, input schedules, numeric readouts, test digests, saved weights and file
hashes. All 760 eligible KC cells outside the directly stimulated A ensemble
also spiked. In forward training, 2,595 of 2,622 teacher spikes occurred outside
the scheduled teaching-current windows; in the no-teacher-current condition,
all 2,621 did. These are model observations, not physiological measurements.

Audit history is retained: the first `audit.json` incorrectly interpreted
per-bin counts as cumulative totals and failed with invalid negative deltas.
That was an auditor bug; the raw experiment was unchanged. The corrected
`audit-final.json` passed, followed by the source-hashed audit linked above,
which also checks nonnegative counts and count conservation. Only the final
source-matched audit is the canonical validation record.

## Interpretation and next decision

The implementation can modify an explicit edge set, persist that parameter
state and change a subsequent neural response without restoring transient
activity. This is a technical parameter-persistence result.

It failed the primary timing and selectivity requirement: reversed
and separated timing converge to the same weight floor and affect untrained
cues. Response decreases alone therefore do not establish associative learning.
The nominally sparse direct-current cue can spread through recurrent circuitry;
the PPL101 model neuron can fire without scheduled teaching current. The native
graph also gives candidate teacher outputs fast signed synaptic effects, which
are not a calibrated neuromodulatory mechanism.

Do not promote this rule into the live body. On resumption, investigate cue
sparsity, teacher baseline/evoked physiology, recurrent propagation and the
distinction between fast transmission and slower modulation. Declare any
revised mechanism and calibration/evaluation split before the next attempt.
Preserve this run as the comparator; do not tune until its controls look right.

An explicit intervening trace-erasure experiment, longer model retention,
reversal, additional seeds, sensory encoding and behavior remain untested.
Resetting all activity before evaluation tests parameter dependence, not the
animal's biological retention interval. The complete organism goal is paused
and remains incomplete.

## Implementation checks and reproduction

Review found and fixed a persistence validation error: a checksum-consistent
two-dimensional trace could have changed destination weights before failing
assignment. All persisted arrays now require aligned one-dimensional shapes;
the regression test confirms malformed state is rejected before mutation.

The FlyGym environment ran 119 discovered tests, with three dependency-specific
skips. The brain environment ran 17 focused tests, including all three skipped
cases. Together this covers **119 distinct passing tests**. Native-current
parity also ran against the full graph as described above.

```powershell
.runtime/flygym/Scripts/python.exe -m unittest discover -s tests -q
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_anatomy tests.test_conditioning tests.test_conditioning_circuit tests.test_conditioning_probe -q
.runtime/brain/venv/Scripts/python.exe scripts/run_conditioning_probe.py
.runtime/brain/venv/Scripts/python.exe scripts/analyze_conditioning_probe.py outputs/conditioning-probe/20260913T090251291425Z-947341b7
```

The probe command starts a new experiment and writes a new run directory; the
analyzer only rereads the saved run and writes a new audit. They are provided
for reproducibility, not scheduled while the goal is paused. The run's
`status: complete` records a finished technical experiment, **not** a passed
biological-learning hypothesis or completion of the organism goal.
