# Odor conditioning on the calibrated brain: eligibility is now cue-specific; timing is not

September 13, 2026. First rerun of the conditioning experiment on the declared
calibrated brain (benchmarks/olfactory-route-measured-slow.json) with odor
cues delivered through the fly's own ORNs via measured transduction, instead
of direct current into hand-picked Kenyon cells.
[Plan](../../benchmarks/conditioning-probe-v2.json); script
`scripts/run_conditioning_probe_v2.py`; same plasticity rule, eligible edge
set (792 left KCg-to-MBON11 edges) and eta as the
[first attempt](2026-09-13-conditioning.md). Cues chosen by rule: A = ORN_DM5,
B = ORN_VA6, the two largest non-shared Kenyon cell sets in the
[slow-inhibition run](2026-09-13-slow-inhibition.md). Three trials per arm,
fresh brain, damping and transduction state for every arm and every test.

Run: [20260913T202445288435Z-3405a327](../../outputs/conditioning-probe-v2/20260913T202445288435Z-3405a327/run.json),
status complete; frozen and weight-reset tests reproduce the baseline files
byte for byte. All technical checks passed. An independent second run
([20260913T202512146351Z-40ecc36c](../../outputs/conditioning-probe-v2/20260913T202512146351Z-40ecc36c/run.json), started separately)
reproduced every number in the table exactly; the experiment is deterministic.

| Arm | Edges changed | Edges below 0.9 | Teacher spikes in 3 trials (inside pulses) | MBON11 L test A / B (baseline 26 / 33) |
| --- | ---: | ---: | ---: | --- |
| forward | 207 | 178 | 122 (12) | 40 / 8 |
| frozen | 0 | 0 | 115 (12) | 26 / 33 |
| backward | 200 | 176 | 113 (22) | 16 / 45 |
| unpaired | 197 | 158 | 115 (12) | 34 / 38 |
| no teacher current | 233 | 149 | 76 (0) | 33 / 27 |

Baseline odor responses: A drives 142 of the 792 eligible Kenyon cells, B
drives 112, and 92 are common to both. In the forward arm 178 presynaptic
cells were depressed, 138 of them in the A set and 109 in the B set.

## What changed since the first attempt

- **Eligibility is now cue-specific.** The first attempt depressed all 792
  edges to the floor in every arm because every Kenyon cell fired. Here only
  the edges of odor-active Kenyon cells change (about 200), and the mean
  weight stays above 0.93 of baseline. The graph is no longer in a global
  state during training.
- **The teacher still fires without teaching current.** Left PPL101 spikes
  about 25 to 40 times per odor presentation on its own, in the baseline
  tests too. So every learning arm, including no-teacher-current, receives a
  teaching signal during the odor, and the order of cue and pulse makes no
  difference to which edges change. The declared rule counts every teacher
  spike as teaching; whether an odor-evoked dopamine neuron response should
  count is a physiology question, not settled by this run.
- **The MBON readout is not yet a usable measure.** With weight changes of
  about 5 percent on 200 edges, test responses moved between minus 25 and
  plus 14 spikes in both directions, and the forward arm increased the
  response to A. The network is deterministic but sensitive; a single 1.2 s
  window of 26 to 45 spikes cannot separate learning from trajectory
  change. A readout with a variance estimate is needed before any claim.
- **The two cues overlap.** 92 of A's 142 eligible cells also respond to B.
  Within the KCg-to-MBON11 subset the rule-chosen pair is not well separated.

## Interpretation

Selective learning is not demonstrated. What is demonstrated is that the
calibrated brain restricts plasticity to the cue's own Kenyon cells, which
the first attempt could not, and that the remaining obstacles are specific:
an endogenous teacher response to odor, a readout without variance, and cue
overlap. Each is a declared next step, none is a tuning:

1. Readout variance: repeat each cue test across declared odor-onset phases
   (for example five onsets spaced 20 ms) and report distributions.
2. Cue separation: choose cue pairs by minimal eligible-set overlap, or
   widen the eligible set to all MBON11 inputs so that odor-specific cells
   dominate.
3. Teacher physiology: measure PPL101's odor response in the model against
   published DAN odor responses before deciding how the rule should treat
   baseline teacher spikes.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_conditioning_v2 -q
.runtime/brain/venv/Scripts/python.exe scripts/run_conditioning_probe_v2.py
```
