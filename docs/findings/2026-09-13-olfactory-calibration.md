# Olfactory calibration: neither the free weight nor the declared sign option gives a working regime

September 13, 2026. Follow-up to the [olfactory route finding](2026-09-13-olfactory-route.md),
in which every ORN type ignited the retained proxy at its source weight. Two
declared changes to the proxy were tested, each only against olfactory regime
and Kenyon cell response fraction. No conditioning outcome took part. No
learning rule, body, encoder or observer participated.

## Frozen protocols

Both runs use the olfactory-route protocol: fresh 166,700-neuron NativeBrain
per condition, 500 ms silence, 1,000 ms constant current 15 (isolated-cell
rate 68 Hz) into all retained ORNs of one type, 1,500 ms silence; sustained
means any whole-graph spike in the final 500 ms. Eleven ORN types were selected
by rule, every fifth in sorted name order.

1. [Weight scale](../../benchmarks/olfactory-route-weight-scale.json): the
   source model's single free parameter (0.275 mV per synapse) scaled
   uniformly to 0.7, 0.5, 0.35, 0.25 and 0.15. Prediction before the run:
   0.7, the source's tested lower bound, still ignites.
2. [Ambiguous sign](../../benchmarks/olfactory-route-ambiguous-sign.json): the
   source's own declared alternative, in which the 3,468 cells with no single
   fast transmitter prediction (unclear, missing, modulator-only, conflicting)
   carry sign -1 on their 1,023,803 outgoing edges instead of +1; scales 1.0
   and 0.35. Prediction before the run: ignition persists at 1.0.

## Evidence

Runs: [weight scale 20260913T174801834035Z-ca78b4f7](../../outputs/olfactory-route/20260913T174801834035Z-ca78b4f7/run.json)
and [ambiguous sign 20260913T175614159607Z-ef006834](../../outputs/olfactory-route/20260913T175614159607Z-ef006834/run.json).
Both complete; source hashes unchanged. Values below are ranges over the 11 types.

| Variant | Scale | Types sustained | Neurons active in final 500 ms | KC responders during stimulus | KC responders shared by all 11 odors | MBON11 L spikes | PPL101 L spikes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| source sign | 1.0 | 53 of 53 (all-type run) | 16,000 to 16,400 | 4,064 (100%) | 4,064 | 311 to 335 | 298 to 321 |
| source sign | 0.7 | 11 | 10,990 to 11,210 | 3,070 to 3,081 (76%) | not computed | 288 to 294 | 270 to 276 |
| source sign | 0.5 | 11 | 5,890 to 6,070 | 1,820 to 1,879 (45%) | not computed | 222 to 230 | 196 to 202 |
| source sign | 0.35 | 11 | 2,390 to 2,430 | 215 to 245 (5.5%) | 208 of 277 union | 0 to 2 | 0 to 2 |
| source sign | 0.25 | 9 | 1,320 to 1,330 | 0 to 19 (0.4%) | 0 of 21 union | 0 | 0 |
| source sign | 0.15 | 2 | 560 to 563 | 0 | 0 | 0 | 0 |
| ambiguous -1 | 1.0 | 10 | 5,250 to 5,410 | 715 to 1,118 (18 to 28%) | 0 of 1,309 union | 0 to 10 | 104 to 114 |
| ambiguous -1 | 0.35 | 5 | 1,120 to 1,140 | 0 to 44 (1%) | 0 of 58 union | 0 | 0 |

Two observations decide the interpretation.

- **Scaling never separates sparse from sustained.** At 0.35 the Kenyon cell
  fraction lands in the published 5 to 10 percent range, but 208 of the 277
  responding cells are the same for every odor, the MBON is silent, and 2,400
  neurons stay active indefinitely. The response is a property of the
  attractor, not of the odor.
- **A persistent antennal-lobe core survives to the lowest scale.** The 563
  neurons still active 1,000 ms after input ends at scale 0.15 are 255
  projection neurons, 165 antennal-lobe local neurons, 131 other central
  neurons and 12 sensory cells. The nine sustained cores at 0.25 share 1,290
  of about 1,320 cells. Within the 0.15 core, positive weight totals 320,500
  units against 68,300 negative. Local neurons supply 167,300 of the positive
  units: 105,100 onto other local neurons and 54,500 onto projection neurons,
  which return 88,400 onto local neurons. The largest single contributors are
  lLN1_bc, lLN2T_a and lLN2T_c, whose transmitter is ground-truth acetylcholine
  in the retained annotation, plus lLN2F_a and v2LN30, which are unclear and
  therefore +1 under the source sign rule.

The ambiguous-sign variant reduces the ignited state (5,400 sustained neurons,
odor-specific Kenyon cell sets with no cell common to all odors) but the
antennal-lobe loop still ignites in 10 of 11 types, PPL101 still fires at over
100 spikes per second in that state, and the MBON is essentially silent.

## Source basis for the next declared hypothesis

Excitatory cholinergic local neurons are real: Shang et al. 2007 (Cell)
described them, and Huang et al. 2010 (Neuron) recorded reciprocal excitatory
connections between them and projection neurons. Yaksi and Wilson 2010 (Neuron)
showed by paired recording that lateral excitation onto projection neurons is
abolished by a gap-junction mutation and not diminished by blocking chemical
transmission, and that these neurons also drive inhibitory local neurons. The
retained proxy converts every chemical synapse count into a fast excitatory
event of fixed size, with no gap-junction model, no short-term synaptic
depression and no spike-frequency adaptation. Those three omissions are
source-declared simplifications, and the identified core is exactly the
circuit where the published physiology says they matter.

## Interpretation

Global ignition is not one bad number. The proxy's antennal lobe holds a
self-sustaining loop between cholinergic local neurons and projection neurons
that no uniform scale removes without also silencing the mushroom body, and
that the source's sign option only weakens. A biologically stated mechanism
is required. Candidates, each a declared hypothesis with published parameters
and a calibration target that excludes any conditioning result:

1. Activity-dependent damping present in every neuron: short-term synaptic
   depression and/or spike-frequency adaptation with published time constants.
2. Circuit-specific correction of excitatory local neuron output according to
   the paired-recording physiology above.

Calibration targets remain olfactory: no sustained activity 1 s after odor
offset, Kenyon cell responders at 5 to 10 percent, and responder sets that
differ between odors.

## Reproduction

```powershell
.runtime/brain/venv/Scripts/python.exe -m unittest tests.test_olfactory_route -q
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-weight-scale.json
.runtime/brain/venv/Scripts/python.exe scripts/probe_olfactory_route.py --plan benchmarks/olfactory-route-ambiguous-sign.json
```
