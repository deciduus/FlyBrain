# World-frame orientation held-out run: recorded controls, bounded result

The completed run is
[`orientation-world-frame-heldout`](../../outputs/orientation-bench/20260913T075557591456Z-orientation-world-frame-heldout/report.html).
Its raw attempts, frozen source snapshot, and the direct record-level check are
retained in [`independent-audit.json`](../../outputs/orientation-bench/20260913T075557591456Z-orientation-world-frame-heldout/independent-audit.json).

## Protocol and recorded outcomes

This was one continuous eight-second, 400-observation trial per condition. It
used two predeclared schedules: +22.5° to -67.5° and -22.5° to +67.5°, changing
at 2.0 s and 6.0 s. On-target fraction counts observations within 30°;
acquisition requires 200 ms continuously inside that zone after a cue change.
The graph, fixed decoder, and engineered motor adapter were unchanged;
learning was off.

| Condition | Angular MAE | On target | Sustained acquisitions after cue changes |
| --- | ---: | ---: | --- |
| Live feedback | 53.65° | 35.75% | 0.42 s; 1.32 s |
| Fixed heading | 64.98° | 16.75% | 0.02 s; not reached |
| Replayed live input | 53.65° | 35.75% | 0.42 s; 1.32 s |
| Replayed input, zero applied motor | 45.00° | 50.00% | not reached; not reached |

The zero-motor aggregate is not evidence of better orientation. Its two
initial cues are ±22.5°, already inside the 30° target window while a stationary
body begins near zero heading. It did not acquire either changed cue. The
live/fixed difference is one recorded trajectory per condition, not an estimate
of general performance.

## Independent record-level audit

The original runner's aggregate hash check examined one of four inputs per
observation; all four were retained in raw records. The independent audit
traversed every `applied_input_steps` record:

- Each condition has 400 observations, four 5 ms sensory steps per observation,
  and **1,600** valid SHA-256 luminance records; the four attempts contain
  **6,400** records in total.
- Live and replay have an exact, ordered match across all 1,600 four-step input
  hashes. Their interval spike counts, active-neuron counts, full selected
  readout maps, decoder records, applied motor drives, and body pose records
  also match exactly. Wall-step duration differs, as expected for host timing,
  and is not a body-pose result.
- Replay and replay-zero have the same ordered 1,600 inputs, spike counts,
  active-neuron counts, selected readouts, decoder records, and replayed
  feedback headings. All 400 replay-zero applied motor drives are `[0.0, 0.0]`;
  399 of its decoded drives were nonzero. Its physical pose diverges after the
  first observation, which is the intended consequence of suppressing applied
  motor output.

These checks establish replay and zero-application bookkeeping in this saved
run. They do not identify a biological causal mechanism or establish robust
steering outside this protocol.

## Comparison limits and provenance

This held-out run changed cue angles and timing relative to earlier orientation
runs. It therefore cannot establish an improvement, a causal comparison, or a
success claim relative to them. The fixed decoder's background bias and the
simplified visual encoding remain material limits.

The run’s frozen source snapshot is authoritative. It records SHA-256 hashes
for the neural runtime (`9f4ec38f…aff869c`), landmark vision
(`b79b814d…ac97b2`), landmark geometry (`056f9e1b…ee1e44`), and orientation
runner (`edc5bd10…a5aaa0`). The current worktree matches the saved vision and
geometry files but not the runtime or runner after later state-hygiene work;
the audit does not treat current source as the implementation that produced
these measurements.
