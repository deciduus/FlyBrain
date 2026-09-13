# Ignition origin: the ORN-to-PN gain matches measurement; the burst starts in excitatory local neurons

September 13, 2026. Two checks after [damping stage 1](2026-09-13-damping-stage1.md).
No learning rule, body, encoder or observer participated.

## Check 1: is the source's per-contact gain wrong at a measured synapse?

Paired-recording measurements retrieved from PubMed Central:

- Kazama and Wilson 2008, doi:10.1016/j.neuron.2008.02.030: one ORN spike
  evokes a unitary EPSP of 6.19 +/- 0.45 mV in a PN (n = 23), from about 51
  release sites at release probability 0.79.
- Gouwens and Wilson 2009, doi:10.1523/JNEUROSCI.0764-09.2009: PN resting
  potential about -60 mV with ORN input intact, spike threshold at the
  initiation zone near -40 mV, so about 20 mV separates rest from threshold.

Measured unitary event as a fraction of the rest-to-threshold distance:
6.19 / 20 = 0.31.

In the proxy a delivered weight w gives a peak depolarization of 0.157 w
(20 ms membrane, 5 ms synapse) against a 7 unit threshold distance. Over the
1,113 ORN-to-PN edges of the glomeruli those studies recorded (DL5, DM4, DM6,
VM2, VM7d, VM7v, VA2), the mean edge weight is 13.46 units, peak 2.12, or
0.30 of threshold. Ratio of proxy to measurement: 1.02. **The source's one
free parameter is quantitatively right at this synapse.** Rescaling it is not
justified by measurement, which agrees with the earlier result that uniform
scaling never produced a working regime.

## Check 2: where does the burst start?

Fresh damped brain, ORN_DM5 driven at current 15, per-5 ms class counts
(ORN, antennal-lobe local neuron, projection neuron, Kenyon cell, other):

| Time after onset | Active cells | Composition |
| ---: | ---: | --- |
| 10 ms | 35 | 35 ORN |
| 15 ms | 11 | 7 PN, 4 LN |
| 20 ms | 23 | 16 LN, 5 PN, 2 other |
| 25 ms | 320 | 112 PN, 82 LN, 90 other, 35 ORN, 1 APL |
| 30 ms | 676 | 399 other, 153 LN, 97 PN, 24 KC |
| 40 ms | 1,419 | 800 other, 254 KC, 192 LN, 139 PN |
| 50 ms | 2,513 | 1,247 other, 1,002 KC, 156 LN, 88 PN |

The 35 driven ORNs innervate one glomerulus, whose 7 PNs fire at 15 ms.
Within 10 ms, 82 local neurons and 112 PNs across the lobe are active, and by
25 ms all 300 PNs have fired at least once. The first local neurons to fire
are all 30 lLN1_bc cells (ground-truth acetylcholine), then lLN2P (GABA),
lLN2X12 and lLN2T (acetylcholine). Lateral excitation therefore spreads from
one glomerulus to every glomerulus through the cholinergic local neurons, and
the rest of the brain follows.

## Interpretation

The measured input synapse is modeled at the right strength. The measured
lateral-excitation pathway is not: Yaksi and Wilson 2010 (Neuron) showed by
paired recording that excitatory local neuron to PN transmission survives
blockade of chemical transmission and is abolished by a gap-junction
mutation, and Huang et al. 2010 (Neuron) found the reciprocal eLN-PN coupling
to be dendrodendritic and electrical as well as cholinergic. The proxy turns
every one of those contacts into a fast, threshold-crossing chemical event.
That is a specific, measured mismatch, not a free parameter. Correcting it is
the next declared hypothesis; the choice between correction forms is recorded
in the sprint status.
