# Body afferent interface specification

September 13, 2026. Backlog priority 5, body afferent interfaces. Declared
before any run. This specifies how FlyGym/MuJoCo body state is mapped onto
annotated sensory neurons of the retained 166,700-cell MaleCNS graph as a
per-step external current vector. It is an interface, not a calibrated
transduction model, and it is not installed in the live observer.

## Question

Which annotated leg mechanosensory populations can receive a body-derived
current under a rule that uses only annotation fields and cited physiology,
and which populations must remain unmapped until a justified body signal
exists?

## What the body exposes today

Measured on the runtime FlyGym model (`make_locomotion_fly`, flat ground,
tibia/tarsus contact): 67 joints, of which 66 are leg hinges (11 per leg:
thorax-coxa yaw/pitch/roll, coxa-trochanterfemur pitch/roll, femur-tibia
pitch, tibia-tarsus1 pitch, four inter-tarsal pitches) plus one free joint.
No joint range limits are declared (`jnt_limited` false everywhere). There
are **no wing, haltere, head, antennal or abdominal joints** in this model;
the rigging lists wing and haltere segments but they are fixed. Gravity is
9,810 mm/s^2 and the thorax subtree mass is 1.024e-3 model mass units, so
body weight is 10.05 force units.

## Annotation fields actually available for sensory cells

From `annotations.feather` restricted to the graph ids:

- `class`: `mechanosensory_proprioceptive` 1,454 cells; `mechanosensory_tactile`
  2,558 cells (4,012 candidates). `mechanosensory` (1,733, Johnston's organ,
  head bristles) is out of scope here.
- `subclass` names the organ: chordotonal organ, campaniform sensilla, hair
  plate, haltere, wing, notum, abdomen, neck, leg, mechanosensory bristle.
- `entryNerve` names the nerve: ProLN, MesoLN, MetaLN (leg nerves of T1, T2,
  T3), ADMN and PDMN (wing/notum), DMetaN (haltere), AbN3, PrN, ProCN, ProAN,
  DProN, VProN.
- `somaSide` is empty for all but 2 of these cells and `somaNeuromere` is
  empty for all of them (sensory somata lie in the periphery). Side is
  therefore taken from `somaSide` when present, else `rootSide` (L/R for
  4,011 cells, unknown for 1). The task's proposed use of `somaNeuromere`
  is not possible with this file; the leg is identified by `entryNerve`.
- No field (`type`, `synonyms`, `matchingNotes`, `instance`, `group`) names
  the claw, club or hook subtypes of the femoral chordotonal organ. Type
  labels are MANC serials (SNpp39 to SNpp60, SApp23) without functional tags.

## Declared mapping rule

Membership is computed by `flybrain.body_afferents.BodyAfferentMap` from the
fields above; no cell id is written by hand.

| Channel | Annotation rule | Body quantity (per leg) | Drive in [0, 1] |
| --- | --- | --- | --- |
| chordotonal | proprioceptive, subclass chordotonal organ, leg nerve | femur-tibia angle theta (deg, from body frames; 180 = straight) and hinge velocity omega (deg/s) | (20/53) clip(abs(theta - 90)/90) + (33/53) clip(abs(omega)/360) |
| campaniform | proprioceptive, subclass campaniform sensilla, leg nerve | ground reaction force component along gravity divided by body weight | clip(load fraction) |
| tactile | tactile, subclass mechanosensory bristle or leg, leg nerve | any ground contact on tibia or tarsus 1 to 5 | 1 if in contact, else 0 |

Every cell in a population receives the same current; rate = peak_rate_hz
times drive; current is the inverse of the declared isolated-cell relation
rate = 1000 / (2.2 + 20 ln(I / (I - 7))) Hz for I > 7 (zero rate maps to zero
current). Output: one C-contiguous float32 vector of length 166,700 per body
step, matching the `step_with_current` contract.

### Physiological basis (verified sources)

- Mamiya, Gurung and Tuthill 2018, Neuron 100:636-650,
  doi [10.1016/j.neuron.2018.09.009](https://doi.org/10.1016/j.neuron.2018.09.009)
  (PubMed 30293823). Note: the task cited this as "Mamiya, Gruenenfelder and
  Tuthill 2018 eLife"; PubMed resolves the femoral chordotonal coding paper
  to the Neuron article with Gurung as second author. Claw neurons respond
  tonically to tibia position, silent near 90 degrees and increasing roughly
  linearly toward ~18 degrees (flexion) or 180 degrees (extension); club
  neurons respond phasically to movement in either direction and to
  vibration; hook neurons respond phasically to flexion (DSI 0.81). Driver
  lines labeled ~20 claw, ~30 club and 3 hook cells of ~135 per FeCO; the
  swing used to span walking speeds was 360 deg/s. These counts set the
  position and movement weights (20/53 and 33/53); the 90-degree null and
  the 360 deg/s reference set the normalisations.
- Tuthill and Wilson 2016, Curr Biol 26:R1022-R1038,
  doi [10.1016/j.cub.2016.06.070](https://doi.org/10.1016/j.cub.2016.06.070)
  (PubMed 27780045). Campaniform sensilla respond to cuticular strain and are
  active when leg movement is resisted (load), not during unresisted movement;
  bristle neurons respond to deflection by contact with a ~1 degree threshold;
  hair plates are deflected at joint folds; the dorsal FeCO cluster encodes
  200 to 800 Hz vibration.
- Tuthill and Azim 2018, Curr Biol 28:R194-R203,
  doi [10.1016/j.cub.2018.01.064](https://doi.org/10.1016/j.cub.2018.01.064)
  (PubMed 29510103): review context for proprioceptor classes.
- Dinges et al. 2021, J Comp Neurol 529:905-925,
  doi [10.1002/cne.24987](https://doi.org/10.1002/cne.24987) (PubMed 32678470):
  campaniform sensilla detect exoskeleton deformation from resisted movement
  or external perturbation, motivating a load signal.
- Wang-Chen et al. 2024, Nat Methods 21:2353-2362,
  doi [10.1038/s41592-024-02497-y](https://doi.org/10.1038/s41592-024-02497-y)
  (PubMed 39533006): the body model, leg adhesion and available observations.
- The MANC companion papers (Takemura et al. 2024; Marin et al. 2024) that
  define the SNpp/SNta/SApp naming and nerve labels were not resolvable in
  PubMed at the time of writing, so no DOI is given for them; the annotation
  file itself is the source used.

### Declared, not measured

- `peak_rate_hz` = 100 Hz at full drive. The sources report calcium signals,
  not spike rates. This maps to a current of 21.68.
- Uniform current within a population. Claw, club and hook subtypes cannot be
  separated by annotation, so no per-cell subtype assignment is made; the
  count-weighted mixture is a population rate, not three cell classes.
- Linear position tuning about 90 degrees and linear movement tuning up to
  360 deg/s, clipped.
- Load normalised by body weight, saturating at one body weight on one leg.
- Contact as a binary drive.

### Explicitly unmapped and why

- Hair plates via leg nerves: FlyGym joints carry no range, and no source
  here gives a deflection threshold in joint-angle terms; without a joint
  excursion reference no rule can be derived.
- Proprioceptive subclass `leg` via leg nerves: organ not identified.
- Wing, haltere, notum, neck, abdomen and every non-leg nerve: the body
  model exposes no corresponding joint or force.
- Club vibration frequency, hook direction selectivity, rapid/slow
  adaptation of any receptor: no simulator signal or no annotation handle.

## Protocol

1. Build the map from `graph.npz` ids and `annotations.feather`; record
   population counts and every unmapped reason (`scripts/summarize_body_afferents.py`,
   output under `outputs/body-afferents/`).
2. Measure body quantities on the runtime model with adhesion off and on
   (`tests/test_body_afferents.py`).
3. Do not inject into the full graph in this sprint. The next experiment
   must declare a per-channel removal/delay intervention before running.