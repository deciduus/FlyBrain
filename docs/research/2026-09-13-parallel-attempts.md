# Parallel attempts: two public MaleCNS/FlyWire whole-brain repositories

September 13, 2026. Two repositories read through their public GitHub
pages and raw files only; no code cloned or run. Everything below is what
the repositories say about themselves. Marked **unconfirmed** where the
claim was not checkable from the text fetched.

## 1. TheMrRaGe/flybrain

Verified links: [repository](https://github.com/TheMrRaGe/flybrain),
[FINDINGS.md](https://raw.githubusercontent.com/TheMrRaGe/flybrain/main/FINDINGS.md),
[README.md](https://raw.githubusercontent.com/TheMrRaGe/flybrain/main/README.md).
Author "Mr. Moon (TheMrRaGe)", code written with Claude; data CC BY 4.0
(MaleCNS v1.0); 39 commits on main; no code license visible on the pages
fetched (**unconfirmed**). The document is dated 10 to 11 September 2026 in
its own section headings, but one results table is labelled "conditioning4c,
October 2026"; that date is inconsistent with the rest and **unconfirmed**.

### Model

Same model class as ours: LIF with Shiu et al. 2024 constants (rest and
reset -52 mV, threshold -45 mV, tau_m 20 ms, tau_syn 5 ms, delay 1.8 ms,
refractory 2.2 ms, 0.275 mV per synapse), MaleCNS connectome filtered to
traced, typed neurons at weight >= 5: 162,517 neurons and 6,138,378
connections (ours: 166,700). Integration step 1.0 ms rather than the
paper's 0.1 ms, stated as "verified statistically equivalent" (**unconfirmed**,
no test shown in the fetched text). Sensory laterality from `rootSide`, as
we do. A "mirrored" graph (`brain_mirrored.npz`) is built to remove the
right-hemisphere tracing bias they measure at 9.7 percent more synaptic
weight.

### Departures from the source model, by their own numbering

- Decision 3: photoreceptor tonic baseline plus a "lamina_hold_frac"
  parameter to make light drive the brain (before: zero descending spikes
  under light).
- Decision 10: Tsodyks-Markram short-term depression, one resource per
  presynaptic neuron, U = 0.08, tau_rec = 480 ms, applied globally; chosen
  because it produced habituation decrement (0.426 last/first) and stimulus
  specificity. The constants are chosen for the outcome, not cited to a
  measurement.
- Decision 12: an APL surrogate as a graded rate with an "apl_scale" of
  0.1 and "kc_thresh" 1.5, tuned to reach 4.9 percent active Kenyon cells.
- Decision 13: antennal-lobe local neurons lLN1/lLN2 "re-signed inhibitory"
  regardless of the consensus transmitter, which changed one glomerulus's
  projection-neuron drive from 45 of 53 to 1 of 53.
- Decision 14: tonic "hold" currents on principal MBONs ("mbon_hold_frac"
  0.85) because MBON13/18/21 were silent under odor.

### Conditioning protocol

Odors are sets of 5 to 8 ORN types chosen for low Jaccard overlap.
Receptors driven at a fraction of a 200 Hz ceiling (0.35 used for the
reported results, "PN about 130 Hz"). Odor 600 ms; punishment is a 70 mV
tonic current onto PPL1-05 during the second 300 ms of the odor; reward is
the same current onto PAM08 for the other odor. Plasticity is depression
only on all 33,496 KC-to-MBON synapses: weight change proportional to a
KC eligibility trace (tau about 1,200 ms) times a phasic dopamine trace
(about 50 ms) through a tanh; learning rate 0.0003 (about 2 percent
depression per trial); 12 trials per arm per seed; readout is a
discrimination index over approach and avoidance MBON groups.

### Controls

- A no-plasticity arm (delta 0.000).
- Paired-seed reversal: each odor pair is run with the punished odor
  swapped, same seed, and the readout must flip sign; 8 of 8 seeds flip.
- A "probe ladder": three linear readouts of the same Kenyon activity
  (unconstrained, anatomical wiring with non-negative weights, and
  decrease-only weights) to bound what depression can express.
- No frozen-weight or weight-reset replay control, no unpaired or backward
  timing arm, and no shuffled-connectivity control (listed as "planned").
- Early conditioning results (five deltas within a measured noise floor)
  are marked retracted in the document itself.

### Claims and evidence, as stated

- Associative conditioning: discrimination index -1.493 (sd 0.057) versus
  +1.096 (sd 0.064) with the contingency reversed, 8 of 8 seeds; each
  dopamine channel moves only its own compartment. Stated as
  "DEMONSTRATED". The document also says the effect runs through
  MBON11/MBON09 at 2 percent of their DAN's peak dopamine, "not principal
  anatomy".
- Learned signal reaches motor neurons at drive 0.35 (wing power and leg
  pools reverse sign with contingency; correlation -0.916 across seeds),
  but not at full drive, where the MB-to-CX convergence layer is 50 to 77
  percent silent during odor. Four proposed fixes are recorded as refuted.
- Steering: DNa family turn index d' 4.21 over 30 trials of 1,000 ms.
- Habituation with the added depression; vision after the tonic baseline.
- Embodied chemotaxis: the fly starved with food present; stated
  unresolved.

### How it differs from ours

- They add outcome-selected mechanisms (global depression constants,
  APL scale, KC threshold, MBON and lamina hold currents, a transmitter
  re-sign for one LN class) to obtain sparse Kenyon codes and working
  readouts. We restrict every change to a measured value with its source
  (Nagel and Wilson 2014, Yaksi and Wilson 2010, Huang 2010, Seki 2010,
  Wilson and Laurent 2005) and record when a measured value fails to fix
  the regime.
- Their punishment is a direct 70 mV current into one DAN type; our
  teacher is scheduled current into PPL101 at the isolated-cell rate, and
  our finding is that the teacher fires on its own in the ignited state,
  which made every timing arm equal.
- Their evidence for association is the seed-paired reversal; ours
  includes frozen and reset-weight exact replays and unpaired/backward
  arms, on which our candidate rule failed. They do not report a global
  ignition; at 1 ms steps with their added depression and hold currents
  the regime is different from ours and not comparable without a run on
  the same graph.
- Their document mixes retracted and current claims in one file with
  labels; ours keeps each attempt in a dated finding.

Nothing from this repository is adopted. Its useful content is the list
of places where the source model is silent (photoreceptor inhibition,
principal MBONs, convergence layer, unclear-transmitter DNs), which
matches our own diagnosis from a different door.

## 2. eonsystemspbc/fly-brain benchmark harness

Verified links: [repository](https://github.com/eonsystemspbc/fly-brain),
[code directory](https://github.com/eonsystemspbc/fly-brain/tree/main/code),
[compare_backend_to_brian2.py](https://raw.githubusercontent.com/eonsystemspbc/fly-brain/main/code/compare_backend_to_brian2.py),
[compare_ground_truth.py](https://raw.githubusercontent.com/eonsystemspbc/fly-brain/main/code/compare_ground_truth.py),
[compare_spike_outputs.py](https://raw.githubusercontent.com/eonsystemspbc/fly-brain/main/code/compare_spike_outputs.py).
GPL-2.0-or-later; 15 commits; FlyWire connectome (about 138k neurons, 5M
synapses) in the Shiu LIF model with activation (Poisson) and silencing
manipulations. Six backends: Brian2 C++ standalone (CPU), Brian2CUDA,
PyTorch CUDA, NEST GPU, GeNN, Brian2GeNN.

### Parity pattern

- **Reference:** Brian2 CPU (`REFERENCE_BACKEND = 'brian2cpp'`) is the
  ground truth; every other backend is compared to it, and
  `compare_spike_outputs.py` also compares every pair.
- **Exchange format:** every backend writes per-spike Parquet with
  columns `time_ms, trial, neuron_index, flywire_id, exp_name`; neurons
  are aligned by `flywire_id`, never by array index.
- **Grid:** run duration `t_run` in {0.1, 1, 10, 100} s and trial count
  `n_run` in {1, 4, 8, 16, 32}, with labelled rounds.
- **Set metrics on active neurons** (at least one spike): Jaccard,
  precision, recall against the reference.
- **Rate metrics on shared active neurons:** Pearson correlation of
  per-neuron rates (spikes / (t_run * n_run)), RMSE and MAE in Hz, median
  and mean percentage difference, and the ten neurons with the largest
  rate deviation.
- **Count metric:** total spikes ratio backend / reference.
- **Timing metric (optional, `--include-timing`):** greedy spike-time
  matching within a tolerance window (default 1.0 ms) giving F1,
  precision, recall and mean/median absolute time difference.
- **Verdicts** in `compare_ground_truth.py`: MATCH if Pearson > 0.99 and
  Jaccard > 0.90; CLOSE if Pearson > 0.95 and Jaccard > 0.80; else
  DEVIATED. `compare_spike_outputs.py` has no pass/fail; it writes
  `pairwise_summary.csv/json`, `parity_rates.csv` and
  `missing_inputs.json`.
- No exact-hash check: parity is statistical, because Poisson input and
  floating-point order differ across backends. Our own parity test is
  stricter (exact per-bin spike-count hashes between the pinned kernel and
  the damped kernel with damping off), which is appropriate for one
  deterministic kernel and would fail across their backends.

### What to copy later

The Parquet-per-spike exchange keyed by a stable body id, the t_run by
n_run grid, and the three-tier metric set (set overlap, per-neuron rate
agreement, timing F1 within a window) with declared thresholds. If we add
a second backend, declare the thresholds in a benchmarks plan before the
run and keep the exact-hash test for the deterministic path.
