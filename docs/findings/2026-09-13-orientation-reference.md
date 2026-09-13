# First paired neural orientation reference

The current fixed neural/body adapter did not orient the body into the declared
30-degree target zone with live heading feedback. This is a negative result for
this implementation and task, not a claim about the biological fly's capacity.

## Evidence

Run: `outputs/orientation-bench/20260913T070854800977Z-orientation-reference`.
Use `corrected-metrics.json` for analysis and `report.html` for the readable
comparison. Raw `results.json` and four `attempt-*.json` files remain unchanged.
The corrected artifact records both the raw-results and plan SHA-256 hashes.

Each condition contains one continuous 18-second trial: three successive
six-second cue schedules, with a declared reversal halfway through each. There
are 900 observations per condition, four 5 ms neural inputs per observation,
and exactly 900 acknowledged 20 ms body steps. The schedules are not independent
replicates; neural state persists between schedules within a condition. Every
condition begins with the same fresh neural/body construction. This is a
predeclared reference, not a generalization study.

| Condition | Angular MAE | Time within 30 degrees | Sustained acquisitions after the three reversals | Maximum body tilt |
| --- | ---: | ---: | --- | ---: |
| Live body-heading feedback | 105.08 degrees | 0% | None | 11.87 degrees |
| Fixed heading supplied to sensory encoder | 74.27 degrees | 30.44% | 1.50 s, 1.10 s, not reached | 9.90 degrees |
| Replay of the live input-heading sequence | 105.08 degrees | 0% | None | 11.87 degrees |
| Same replay with motor output set to zero | 90.00 degrees | 0% | None | 1.67 degrees |

Acquisition requires 200 ms of contiguous observations in the target zone,
inside the changed cue's own interval. Body heading, rather than the heading
fed to the encoder, is scored. The target is taken from the stimulus actually
applied during each observation; an observation ending at a cue boundary still
belongs to the cue that just ended. No runtime errors or missing heading samples
occurred in this reference.

`independent-audit.json` checks all 3,600 input hashes per replay condition,
step sequences, timestamps, recorded spike totals, readout rates, decoded drives,
and body poses. Both replay conditions match the live run's input hashes, spike
totals, readout rates, and decoded outputs exactly. Ordinary replay also matches
the live trajectory exactly. The zero-motor condition preserves that neural
response while applying `[0,0]` throughout; its body settles near 0.4 degrees.
This audit compares recorded totals/readouts, not unrecorded per-neuron voltage
or every neuron's complete spike train.

The first smoke attempt (`20260913T070458089054Z-orientation-smoke`) is retained
with a superseding note: it replayed post-step body heading instead of the
pre-step heading seen by the sensory encoder. The corrected smoke is
`20260913T070814409648Z-orientation-smoke`. The later acquisition-window
correction was applied to saved reference measurements without rerunning or
overwriting the raw trial. It did not change this reference's reported
acquisitions.

## Interpretation

The feedback path changes behavior, but adding it did not improve the declared
orientation objective here. The fixed-heading control's better score does not
establish natural visual navigation: it follows a different sensory sequence and
can enter the target zone through the engineered decoder and gait's dynamics.

The live run repeatedly settled with substantial angular offset from the cue.
For example, its 3-second endpoint was 176.5 degrees for a 90-degree cue, and
its 6-second endpoint was -9.8 degrees for a -90-degree cue. An encoder coordinate
offset, lateralization/sign convention, decoder asymmetry, or the dynamics of
this circuit/CPG combination could contribute. These are hypotheses, not a
diagnosis or permission to relabel the target after seeing the trajectory.

The 166,700-cell retained connectome, uniform approximate LIF dynamics, inferred
retinal UV map, fixed visual-neuron readout, and conventional gait controller
are distinct parts of the tested system. No plasticity or learning was enabled.
The quiet natural-role comparison channels remain an unresolved biological
mapping question.

## Next decision

Keep this result as the baseline. Before adding plasticity, independently map
the response to a predeclared sweep of cue bearings and test the sign of the
body's response to paired motor commands. Record retinal population activation,
neural readout, actual turn rate, and the coordinate conventions at each boundary.
Use fresh construction and repeated or mirrored conditions to separate history
from directional response. Reserve different bearings and transition timings
for evaluating any revised mapping; do not optimize and score on this same trace.

Wing mechanics and the focused Blender inspection can proceed as an embodiment
study with their own evidence. Neither repairs this neural orientation result
automatically. A future robotics branch will need the same explicit sensor and
actuator interfaces plus feasible physical limits.
