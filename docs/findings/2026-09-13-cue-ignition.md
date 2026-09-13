# Cue ignition: the retained graph is bistable, silent or globally active

September 13, 2026. Diagnosis of the [conditioning result](2026-09-13-conditioning.md),
restart backlog priority 1. Isolated whole-graph neural experiment; no learning
rule, body, sensory encoder or observer participated.

## Question and frozen protocol

Why did the candidate teacher neuron (left PPL101, source ID 11900) fire
thousands of times without scheduled teaching current, and why did every
eligible KC cell spike during a 32-cell cue?

The [plan](../../benchmarks/cue-ignition.json) declared 13 conditions and four
predictions before the run. Each condition builds a fresh 166,700-neuron
NativeBrain and runs 3,000 ms: 500 ms no input, 1,000 ms stimulus, 1,500 ms
no input. **Sustained** was defined before the run as any whole-graph spike in
the final 500 ms, which begins 1,000 ms after all input ends. With a 20 ms
membrane, 5 ms synapse and 1.8 ms delay, activity cannot last that long unless
the graph regenerates it. Cue cells are the first k cells of the conditioning
probe's cue A, in its saved partition order; cue B is the same probe's cue B.
Teacher pulses reuse 20 ms at current 30.

## Evidence

Run: [20260913T162919197663Z-524273b1](../../outputs/cue-ignition/20260913T162919197663Z-524273b1/run.json).
Per-condition five-ms counts for all 792 eligible KC cells, the teacher and
the MBON, whole-graph totals, per-window whole-graph per-neuron totals and
full-count hashes are retained beside it. Status complete; source hashes unchanged.

| Condition | Cue cells | Current | Neurons active during cue | Sustained | Whole-graph spikes per 5 ms, final 500 ms | Neurons active, final 500 ms | Teacher spikes during cue / final 500 ms | MBON spikes during cue |
| --- | ---: | ---: | ---: | --- | ---: | ---: | --- | ---: |
| silence | 0 | 0 | 0 | no | 0 | 0 | 0 / 0 | 0 |
| teacher only | 0 | 0 | 4 | no | 0 | 0 | 8 / 0 | 8 |
| cue A | 1 | 30 | 2 | no | 0 | 0 | 0 / 0 | 0 |
| cue A | 2 | 30 | 3 | no | 0 | 0 | 0 / 0 | 0 |
| cue A | 4 | 30 | 8 | no | 0 | 0 | 0 / 0 | 0 |
| cue A | 8 | 30 | 13 | no | 0 | 0 | 0 / 0 | 0 |
| cue A | 16 | 30 | 8,489 | **yes** | 6,002 | 16,287 | 134 / 165 | 153 |
| cue A | 32 | 30 | 17,761 | **yes** | 5,983 | 16,235 | 309 / 165 | 326 |
| cue A | 32 | 15 | 18,181 | **yes** | 5,971 | 16,155 | 294 / 165 | 312 |
| cue A | 32 | 10 | 18,301 | **yes** | 5,980 | 16,169 | 287 / 165 | 302 |
| cue A | 32 | 8 | 17,986 | **yes** | 6,002 | 16,313 | 284 / 165 | 298 |
| cue A | 32 | 7 | 0 | no | 0 | 0 | 0 / 0 | 0 |
| cue B | 32 | 30 | 18,124 | **yes** | 6,000 | 16,178 | 302 / 165 | 321 |

Three of the four predictions held as stated; the fourth was the measurement.
The boundary lies between 8 and 16 directly driven cells. Current only matters
through the single-cell threshold: 7 units cannot fire an isolated model cell,
8 can, and 8, 10, 15 and 30 all ignite the same state.

Below the boundary, the cue drives almost nothing beyond the stimulated cells
themselves (13 neurons for 8 cue cells), the teacher and the MBON are silent,
and the graph is silent 1,500 ms after onset in every case. Above it, the state
is the same whichever cue started it: about 16,200 neurons firing, about 6,000
spikes per 5 ms across the graph, the teacher at 165 spikes per 500 ms
(330 Hz) and every one of the 792 eligible KC cells active. Composition of the
sustained set is stable across conditions: about 12,100 central-brain intrinsic
neurons, 1,450 to 1,500 VNC intrinsic, 700 to 760 central-brain sensory and
optic-lobe intrinsic each, about 280 descending and 230 VNC motor neurons.
The retained graph's teacher-to-KC edges are positive (2 to 3 units), so the
candidate teacher excites the candidate cue cells by fast transmission.

## Interpretation

The conditioning probe operated entirely in the ignited state. Every arm
received a 32-cell cue, so the graph entered the same global attractor and the
teacher fired at 330 Hz for the rest of the trial, gating depression on all 792
edges regardless of timing. The result was determined by the network regime,
not by the rule's timing terms. The "no teacher current" control was therefore
never a no-teacher condition.

In this model configuration there is no intermediate regime for the intended
experiment. Below ignition, the cue does not reach the MBON at all (0 spikes).
Above ignition, the whole graph is active and the cue identity is lost. Cue
sparsity, current and teacher-pulse timing cannot fix this on their own; they
only pick a side of the boundary. Fixed-weight recurrent excitation in a
uniform LIF proxy, with no adaptation, no inhibitory balance calibration and
fast excitatory dopamine-neuron edges, is the identified cause.

This is a property of the retained proxy, not a measurement of the animal.
Any change to it (weight scaling, inhibitory or adaptation mechanism, receptor
sign assignment, slower neuromodulatory action for PPL101-class neurons) is a
declared physiological hypothesis that must be specified, and its calibration
data separated from its evaluation, before another conditioning attempt.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_cue_ignition -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_cue_ignition.py
```

The probe writes a new run directory each time. The 13 conditions took about
two minutes; ignited conditions cost about 16 s of native time each, silent
ones under a second.
