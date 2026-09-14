# Audited lobe: the driven glomerulus now responds at measured rates; rest is still too active

September 13, 2026 (run at 00:13 on September 14, UTC). Declared audit
corrections from [al-class-pairs.md](../research/2026-09-13-al-class-pairs.md)
applied on the resting configuration: heterotypic PN-to-PN edges zero (18,200
edges; sister-PN edges, 5,352, kept), glutamatergic LN-to-PN zero (3,608),
eLN-to-iLN 0.9 units (4,572), on top of the presynaptic factor, resting-tone
cap and measured PN-to-eLN strength. No learning rule, body, encoder or
observer participated.

Run: [20260914T001318565817Z-c2f06ec6](../../outputs/olfactory-route/20260914T001318565817Z-c2f06ec6/run.json), complete.

| Measure | Value | Target |
| --- | ---: | --- |
| Rest: PN / KC / LN / MBON, Hz | 30.2 / 1.3 / 68.5 / 5.4 | 3 to 5 / about 0 / 2 to 10 / 5 to 10 |
| Odor: own-glomerulus PN mean over the 1 s odor, 9 types | 92 to 216 Hz | peak about 200, sustained 50 to 100 (Bhandawat 2007) |
| Odor: all-PN mean during odor | 28 Hz (unchanged from rest) | |
| Kenyon cells active during odor | 206 to 277 | 5 to 10 percent, but 170 of the 405 union also fire at rest |
| MBON11 L during odor | 0 to 1 | about 118 in 1.4 s (Hige 2015) |

## What this shows

- For the first time the odor reaches its own glomerulus at measured
  strength: the driven projection neurons fire 92 to 216 Hz for the odor
  second while the rest of the lobe's projection neurons stay at their
  resting rate. This is the response Bhandawat and Wilson recorded, and it
  appeared once the graph's unmeasured lateral connections were set to their
  measured values rather than to the per-contact default.
- Rest is still 6 to 8 times too active in the lobe, and rose slightly when
  eLN-to-iLN was weakened (less inhibition). The Kenyon cells that fire
  during an odor are mostly the resting set, so there is no odor code yet
  at the mushroom body, and MBON11 is silent.

## Interpretation

The odor-evoked stage now behaves; the resting stage does not. The resting
drivers with no measurement are ORN-to-LN (350 ORN inputs per inhibitory
local neuron in the graph) and the spontaneous ORN rate itself, which is
uniform 5 to 10 Hz here while the measured per-receptor values (Hallem and
Carlson 2006 Table S1, five receptors under 5 spikes/s) are unresolved. The
next declared step is the resting drive composition onto local neurons and
projection neurons, and the per-receptor spontaneous rates if the
supplementary table can be obtained. No parameter is changed by this
finding.
