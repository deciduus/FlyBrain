# Tonic input sustains the current visual-to-BCI response

The predeclared intervention localizes a dependency in the fixed MaleCNS model:
with lamina input at 0 or 6 model-current units, retinal cells respond to light
but the selected downstream readouts are silent. At 12 units, activity reaches
the fixed BCI even with a dark retina. This does not identify a biologically
correct setting. It shows why removing the imposed input alone is insufficient
to recover a useful visual pathway.

## Experiment and evidence

Run: `20260913T082846662067Z-653f0f77`.

- [Declared plan](../../benchmarks/tonic-input.json)
- [Run and condition index](../../outputs/tonic-input/20260913T082846662067Z-653f0f77/run.json)
- [Evidence manifest](../../outputs/tonic-input/20260913T082846662067Z-653f0f77/evidence-manifest.json)
- [Independent population and record audit](../../outputs/tonic-input/20260913T082846662067Z-653f0f77/population-audit-20260913T083207278001Z.json)
- [Structural input-population audit](../../outputs/visual-interface-audit/20260913T082755927443Z/audit.json)

Each of 24 conditions constructed a fresh full 166,700-neuron NativeBrain.
Six fixed inputs were tested at tonic currents 0, 6 and 12: dark retina,
annotation-left, annotation-right, bilateral retinal stimulation, and world
beacons at -90 and +90 degrees. The dark/left/right conditions were repeated
at 0 and 12. Every condition lasted one simulated second: 50 observations,
four 5 ms neural inputs per observation. The final 0.5 s was summarized.
No body was driven, learning was off, and no fitted parameter or default
selection was part of this protocol.

All six fresh-state repeat comparisons matched exactly, excluding wall time.
The saved input arrays matched across all three currents for every stimulus.
The independent audit rehashed 53 evidence files, checked all 4,800 individual
5 ms input records and their timing, verified full-cell count conservation,
and compared repeated observation records and per-cell arrays. Source hashes
were stable across the recorded experiment.

## Observations

At currents 0 and 6, full-cell total and late-window spike-count arrays were
identical for each stimulus. Dark trials were silent. Illuminated trials had
retinal activity, but the BCI and natural-role comparator outputs were zero.

At current 12, the last-half-second observations were:

| Input | Mean spikes per 20 ms, whole graph | Normalized adapter turn | Mean injected-lamina rate per cell, Hz |
| --- | ---: | ---: | ---: |
| Dark retina | 5,358.80 | +0.2505 | 32.245 |
| Annotation left | 7,753.36 | -0.2513 | 29.055 |
| Annotation right | 10,300.36 | +0.8600 | 26.678 |
| Bilateral retina | 12,724.20 | +0.3931 | 23.678 |
| World beacon -90 degrees | 8,377.76 | +0.4831 | 27.991 |
| World beacon +90 degrees | 7,324.00 | +0.0760 | 28.935 |

Adapter turn is the existing fixed decoder's dimensionless output, not physical
yaw and not an anatomical motor command. The lamina rates are raw late-window
spikes divided by population size and 0.5 seconds, not the decoder's smoothed
per-cell rates. The anatomical aggregation was performed after the run and is
descriptive rather than a new held-out evaluation.

The named T4a-d and T5a-d populations had no spikes in these late windows.
The selected DNa02/DNp09/MDN/MN9 comparator stayed silent. These were stationary
inputs, not a moving-edge or direction-selectivity experiment. Their silence
does not establish that the cells cannot respond under another protocol.

## Mechanistic interpretation

The source uses a uniform LIF proxy with resting/reset voltage -52 and a strict
spike threshold above -45. For an isolated cell with no synaptic input, a
constant drive below or equal to 7 cannot cross that threshold from rest;
12 can. The 7-unit boundary is an algebraic consequence of this implementation,
not a measured fly resting-current requirement. The test points 0/6/12 were
declared before execution, and the threshold prediction was recorded before
the results were reported.

All mapped retinal outgoing edges are negative in the retained graph. Light
therefore injects activity through an inhibitory presynaptic population, while
the artificial tonic current supplies baseline activity to L1/L2/L3/L5. The
observed loss of downstream output when that current is removed is consistent
with this particular spiking representation. It does not establish that the
animal needs the same imposed input or that lowering current fixes the
directional bias.

The structural audit adds an independent boundary concern: mapped retinal
coverage is 1,107 left and 2,228 right cells, grouped into 300 and 525 inferred
columns. Source R1-R6 counts are 1,112 and 2,265; the 42 unmapped source IDs are
retained in the audit. This is coverage of one reconstruction and its mapping.
It is not evidence of a biological twofold difference in eye capacity, nor does
it identify the cause of the biased decoder or justify normalizing it away.

## Decision

Keep the existing runtime setting as an explicitly approximate baseline. The
next revision must address sensory geometry and early-vision dynamics as
separate hypotheses. Use the [compound-eye evidence](../research/2026-09-13-compound-eye-calibration.md)
to constrain optical axes and sampling, and the [visual-dynamics review](../research/2026-09-13-visual-dynamics-evidence.md)
to define ON/OFF, adaptation and motion-response experiments on the retained
populations. Keep calibration stimuli separate from untouched evaluation.

Do not add a successful steering fallback to conceal a silent or biased neural
response. Preserve the current adapter as an accounted-for comparator. Neural
persistence and a justified learning/retention experiment can progress alongside
this sensory work under the [full organism goal](../organism-goal.md).
