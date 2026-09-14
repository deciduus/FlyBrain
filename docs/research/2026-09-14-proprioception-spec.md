# Proprioception sensory-interface specification

September 14, 2026. Declared before any run. This specifies how FlyGym/MuJoCo
per-leg body state is mapped onto annotated **leg proprioceptors** of the
retained 166,700-cell MaleCNS graph as a per-step external current vector, so
the brain feels where its legs are and how loaded they are (the walking-feedback
sense the gait research called essential). It is an interface, not a calibrated
transduction model, and it is not installed in the live observer here.

Implemented in `flybrain/proprioception.py`, mirroring the olfactory door:
`ProprioceptorIndex` is the analogue of `odor_world.ReceptorIndex` (membership
from annotations only); `ProprioceptiveTransduction` is the analogue of
`ORNTransduction`/`sample_odor` (declared drive relations, and a `current`
method turning a body-state dict into a per-neuron current vector). It is the
dedicated proprioceptive twin of the combined proprioceptive+tactile map in
`flybrain/body_afferents.py`, and reuses that module's MuJoCo reader through
`ProprioceptiveTransduction.body_state_from_sample` rather than duplicating the
contact/force pass.

## Question

Which annotated leg-proprioceptor populations can receive a body-derived current
under a rule that uses only annotation fields and cited physiology, and which
must remain unmapped until a justified body signal exists?

## What the body exposes (measured; see the body-afferents spec)

`make_locomotion_fly`, flat ground: 6 legs x 7 joints, femur-tibia hinge angle
recoverable from body frames (180 = straight), hinge angular velocity from qvel,
and per-leg ground reaction force from a contact pass (normalised by body weight,
10.05 force units). No wing/haltere/head/abdominal joints; no declared joint
range limits, so no joint-excursion reference exists.

## Populations in the graph (class `mechanosensory_proprioceptive`, 1,454 cells)

Measured over the retained graph ids (`ProprioceptorIndex.from_annotations`):

| subclass | leg nerves (ProLN/MesoLN/MetaLN) | other nerves | total |
| --- | --- | --- | --- |
| chordotonal organ | 392 (ProLN 36, MesoLN 163, MetaLN 193) | ProCN 33 | 425 |
| campaniform sensilla | 12 (4/4/4) | ADMN 218, DMetaN 195, none 1 | 426 |
| hair plate | 60 (ProLN 1, MesoLN 33, MetaLN 26) | DProN 6, PrN 35, VProN 12 | 113 |
| leg | 180 (ProLN 23, MesoLN 83, MetaLN 74) | ProAN 8, VProN 2 | 190 |
| haltere / wing / notum / abdomen / neck / na | -- | -- | 250 |

Side is `somaSide` when present (empty for all but ~2 cells here), else
`rootSide`: L 735, R 718, unknown 1.

## Declared mapping rule

Membership is computed by `ProprioceptorIndex` from `class`, `subclass`,
`entryNerve` and side; no cell id is written by hand. A population is named
`organ:neuromere:side` (e.g. `chordotonal:T2:L`), neuromere from the leg nerve
(ProLN->T1, MesoLN->T2, MetaLN->T3). Only two organs are driven:

| Channel | Annotation rule | Body quantity (per leg) | Drive in [0, 1] |
| --- | --- | --- | --- |
| chordotonal | proprioceptive, subclass chordotonal organ, leg nerve | femur-tibia angle theta (deg, 180 = straight) and hinge velocity omega (deg/s) | (20/53) clip(\|theta - 90\|/90) + (33/53) clip(\|omega\|/360) |
| campaniform | proprioceptive, subclass campaniform sensilla, leg nerve | ground reaction force / body weight | clip(load fraction) |

Every cell in a population receives the same current; rate = `peak_rate_hz` *
drive; current is the inverse of the shared isolated-cell relation
rate = 1000 / (2.2 + 20 ln(I / (I - 7))) Hz for I > 7 (zero rate -> zero
current). Output: one C-contiguous float32 vector of length 166,700 per body
step, matching the `step_with_current` contract.

### Coverage (built over the real graph)

- Proprioceptive cells: **1,454**. Mapped: **404** (chordotonal 392, campaniform 12).
  Unmapped: **1,050**.
- chordotonal by neuromere: T1 36 (L 23 / R 13), T2 163 (80 / 83), T3 193 (93 / 100).
- campaniform by neuromere: T1/T2/T3 = 4 each (2 per side).

### Measured transduction (verified sources)

According to PubMed:

- **Chordotonal / femoral chordotonal organ (FeCO).** Mamiya, Gurung & Tuthill
  2018, *Neuron* 100:636-650,
  doi [10.1016/j.neuron.2018.09.009](https://doi.org/10.1016/j.neuron.2018.09.009)
  (PMID 30293823). Two-photon calcium imaging of leg proprioceptors during
  controlled tibia movement: one axon group encodes tibia position
  (flexion/extension), another movement direction, a third bidirectional
  movement and vibration. Claw (tonic position) neurons are silent near 90 deg
  and rise roughly linearly toward flexion/extension; the swing spanning walking
  speeds was 360 deg/s. Driver-line counts (~20 claw, ~30 club, 3 hook) set the
  position/movement weights 20/53 and 33/53; the 90-deg null and 360 deg/s set
  the normalisations. (The task cited this as "Mamiya et al. 2018 Cell"; PubMed
  resolves the coding paper to *Neuron*, Gurung second author.)
- **Campaniform sensilla (CS).** Zill, Dallmann, Buschges, Chaudhry & Schmitz
  2018, *J Neurophysiol* 120:1807-1823,
  doi [10.1152/jn.00371.2018](https://doi.org/10.1152/jn.00371.2018)
  (PMID 30020837): CS firing frequency reflects the magnitude of ground reaction
  forces and is graded to force amplitude -- the basis for a load-fraction drive.
  Szczecinski, Dallmann, Quinn & Zill 2021, *Bioinspir Biomim* 16,
  doi [10.1088/1748-3190/ac1ced](https://doi.org/10.1088/1748-3190/ac1ced)
  (PMID 34384067): CS discharge is proportional to instantaneous force relative
  to an adaptive variable, with strong rate-sensitivity and hysteresis (dF/dt) --
  the dynamics deliberately left unmapped here.
- Supporting review context (verified in the body-afferents spec): Tuthill &
  Wilson 2016, doi [10.1016/j.cub.2016.06.070](https://doi.org/10.1016/j.cub.2016.06.070);
  Tuthill & Azim 2018, doi [10.1016/j.cub.2018.01.064](https://doi.org/10.1016/j.cub.2018.01.064).

### Declared, not measured

- `peak_rate_hz` = 100 Hz at full drive (maps to current 21.68). The sources
  report calcium signals or afferent discharge, not graph-cell spike rates.
- Uniform current within a population (claw/club/hook carry no annotation label).
- Linear position tuning about 90 deg and linear movement tuning to 360 deg/s.
- Load normalised by body weight, saturating at one body weight on one leg.

### Explicitly unmapped and why (1,050 cells)

- **hair plate via leg nerves (60): joint position at extremes is real coding
  (Tuthill & Wilson 2016), but FlyGym joints carry no range limit and no source
  here gives a deflection threshold in joint-angle terms, so no honest
  excursion-referenced rule can be derived.** Reported, not driven.
- proprioceptive subclass `leg` via leg nerves (180): organ not identified.
- chordotonal via ProCN (33), hair plate/leg via non-leg nerves (63): not a
  T1/T2/T3 leg nerve.
- haltere, wing, notum, abdomen, neck and campaniform via ADMN/DMetaN (~665):
  the body model exposes no matching joint or force.
- Club vibration frequency, hook direction selectivity, and CS rate/adaptation
  dynamics: no simulator signal or no annotation handle.

## Protocol

1. Build the map from `graph.npz` ids and `annotations.feather`; the module
   `__main__` prints coverage per organ, neuromere and side (validated above).
2. Feed a body-state dict (leg keys `LT1..RT3`) per step, or bridge the existing
   `FlyGymBodyAfferentReader`/`BodyAfferentSample` via `body_state_from_sample`.
3. Do not inject into the full graph in this sprint. The next experiment must
   declare a per-channel removal/delay intervention before running.
