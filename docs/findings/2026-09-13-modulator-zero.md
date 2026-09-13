# Modulator wires silenced: the rule's sign now reaches the readout, but the readout sits at zero

September 13, 2026. Declared in the
[timing-rule finding](2026-09-13-timing-rule.md): cells whose consensus
transmitter is dopamine, octopamine or serotonin carry no fast synaptic
weight and remain teaching signals only. Two runs, both complete with all
technical checks passed.

## Olfactory regime check

[20260913T221332635391Z-c51ce522](../../outputs/olfactory-route/20260913T221332635391Z-c51ce522/run.json):
ten antennal ORN types, measured transduction. Settling in 10 of 10 (the two
residual sets of the previous run are gone). Kenyon cell responders 0 to
8.1 percent, graded by type as before. PPL101 still responds to odor (4 to 19
spikes). MBON11 L: 0 spikes for every odor; MBON11 R: 0 to 4. The regime
holds; the readout cell has gone silent.

## Conditioning, rule 2, Handler-matched block

[conditioning-probe-v5](../../outputs/conditioning-probe-v2/) (latest run
directory), plan `benchmarks/conditioning-probe-v5.json`.

| Arm | Edges changed | Below 0.9 | Above 1.1 | Teacher spikes | MBON11 L test A (baseline 0.0 +/- 0.0) | test B (baseline 0.0 +/- 0.0) |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| forward | 191 | 178 | 0 | 136 | 0.0 +/- 0.0 | 0.0 +/- 0.0 |
| frozen | 0 | 0 | 0 | 136 | 0.0 | 0.0 |
| backward | 172 | 0 | 172 | 148 | 3.6 +/- 1.7 | 2.8 +/- 1.1 |
| unpaired | 182 | 114 | 0 | 158 | 0.0 | 0.0 |
| no teacher current | 186 | 67 | 0 | 39 | 0.0 | 0.0 |

## What this shows

- With the dopamine drive removed, MBON11's odor response is carried by its
  Kenyon cell input alone, and that input does not reach threshold: about
  145 eligible cells at 0.6 mV per spike against 2,600 units of inhibition
  from APL and other MBONs. The baseline is zero, so depression cannot show.
- Potentiation does show. The backward arm, which the measured rule turns
  into strengthening (172 edges up to 1.8 times), is the only arm with a
  nonzero response after training, 3.6 spikes for A. That is the first time
  a change at the eligible synapse reached the readout in the predicted
  direction. It is not cue-specific: B also rose to 2.8, and A and B share
  92 of their eligible cells.
- The rule itself behaves as measured in every arm: forward depresses only,
  backward potentiates only, unpaired and no-teacher arms carry only the
  endogenous-teacher depression.

## Interpretation

The chain now works end to end in mechanism: odor to sparse Kenyon cells,
order-dependent plasticity at the measured synapse, and a readout that
depends on that synapse. What is wrong is quantitative: the proxy's
KC-to-MBON drive is too weak relative to the MBON's inhibition to produce
the robust odor responses recorded in MBON-gamma1pedc (Hige et al. 2015),
so the readout has no room to fall. The next measured comparison is that
synapse and that cell: the recorded odor-evoked firing of MBON-gamma1pedc
and the unitary KC-to-MBON strength against the proxy's 0.6 mV per spike,
in the same way ORN-to-PN was checked. Declared before any change.
