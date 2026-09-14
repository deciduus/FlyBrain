# Declared interface: an antennal-mechanosensation door (hearing, wind, gravity)

September 14, 2026. Written before `flybrain/antennal_mechanosensation.py` was
exercised. This declares how air-particle motion (sound, wind) and gravity in
the arena become current on the Johnston's-organ (JO) neurons of the retained
166,700-neuron MaleCNS graph. It is the auditory/vestibular counterpart of the
[olfactory door](../../flybrain/odor_world.py): an external stimulus in, a
per-neuron current vector out, nothing else. No learning rule, decoder, reward,
action, cue label or full-brain simulation takes part. The module is exercised
only by `scripts/validate_antennal_mechanosensation.py` on the real graph.
Every DOI below was verified through PubMed before it was written here.

## 1. Why the stimulus is external

FlyGym does not simulate air acoustics or a moving air medium. The stimulus is
therefore declared as an **external** scalar/vector the arena must provide:

    wind_vector  (3,)  air velocity in the world frame (arbitrary units)
    sound_amp    scalar >= 0   near-field sound amplitude (arbitrary units)
    sound_hz     scalar > 0    sound frequency in Hz
    body_quat    (4,)  body orientation quaternion (w, x, y, z), body->world

The one body signal that FlyGym *does* expose is orientation: `body_quat` is
read from the free-joint quaternion `qpos[3:7]`
(`stimulus_from_simulation`). Gravity is a fixed world-down unit vector; the
quaternion rotates it into the body frame, so tilting the body changes the
gravity cue on the antennae with no extra arena input.

## 2. Cell selection (measured annotation columns)

The retained graph annotates 1,733 cells with `class == "mechanosensory"`
(JO neurons + head/leg bristles + pharyngeal sensilla). A cell is treated as a
Johnston's-organ neuron when, and only when:

    class == "mechanosensory"  AND  type starts with "JO"  AND  entryNerve == "AN"

This selects **672** JO neurons; all 672 enter through the antennal nerve (AN),
so none are excluded on the nerve test. The other 1,061 mechanosensory cells
(head/leg bristles `BM*`, taste/pharyngeal) are excluded and counted. Columns
come from `.runtime/brain/data/annotations.feather` joined to the graph ids in
`.runtime/brain/source/outputs/doom/malecns_v1/graph.npz` on `bodyId`, loaded
through `scripts.probe_olfactory_route.load_annotations`.

## 3. Functional channels = the connectome `subclass` (MEASURED)

Kamikouchi et al. 2009 (Nature 458:165-171, **doi:10.1038/nature07810**, "The
neural basis of Drosophila gravity-sensing and hearing") show that JO houses
distinct clusters: sound-sensitive neurons (which express the mechanotransducer
NompC) and gravity-sensitive neurons, with different response characteristics
and different central projections. Yorozu et al. 2009 (Nature 458:201-205,
**doi:10.1038/nature07843**, "Distinct sensory representations of wind and
near-field sound in the Drosophila brain") show that wind and near-field sound
(courtship song) activate distinct JO populations: sound neurons are **phasic**,
responding to small **bidirectional** displacements; wind/gravity neurons are
**tonic**, responding to **unidirectional static deflection of larger
magnitude**.

The retained connectome annotates exactly these clusters in its `subclass`
column, so the functional split is a **measured annotation, not a guess**:

| Channel (subclass) | Cells | L | R | Anatomical subgroups | Stimulus |
| --- | ---: | ---: | ---: | --- | --- |
| `auditory`     | 114 |  62 |  52 | JO-A (50), JO-B (part) | near-field sound / song |
| `wind_gravity` | 475 | 228 | 247 | JO-C{A,L,M}, JO-D, JO-E{D,V}, JO-B (part) | wind + gravity (static deflection) |
| `grooming`     |  65 |  40 |  25 | JO-FV, JO-FD | (not an air/gravity transducer) |

18 further JO cells carry no `subclass` string and are left unmapped (reported,
not driven). Side is taken from `rootSide` (`somaSide` is empty for all JO
cells). Anatomical subgroup counts (JO-A 50, JO-B 88, JO-CA/CL/CM 68, JO-D 8,
JO-ED 91, JO-EV 176, JO-F 78, JO-mz 11, JO-unclear 102) are reported for
coverage; the drive is keyed on the subclass, not the letter.

The `grooming` (JO-F) cells are antennal-grooming-related, not air/gravity
transducers, so they are given a named group but receive **no** external drive.

## 4. Mapping stimulus -> current

### 4.1 Wind + gravity channel (tonic, unidirectional)

Each antenna has a declared aristal deflection axis (unit vector, body frame:
+x forward, +y left, +z up). Wind and gravity are rotated from world into body
frame (`world_to_body` using `body_quat`), summed as a static load, and
projected onto each side's axis:

    static_L = (wind_body + g * gravity_body) . LEFT_ANTENNA_AXIS
    static_R = (wind_body + g * gravity_body) . RIGHT_ANTENNA_AXIS

The projection is **rectified** (negative -> 0), giving the unidirectional,
per-side response of Yorozu 2009: left and right axes differ in the y sign, so
the two antennae report the direction of air flow / body tilt (a rudimentary
wind-direction / gravity map). Unknown-side cells (none in this graph) would
take the mean of the two sides.

### 4.2 Sound channel (phasic, bidirectional, frequency-gated)

Sound amplitude is gated by a frequency-tuning curve and delivered
**symmetrically** to both antennae (near-field song is bidirectional, and no
sound direction is provided):

    gated = sound_amp * exp(-((f - 250 Hz) / 120 Hz)^2)

### 4.3 Stimulus -> rate -> current

Each channel input `x` becomes a rate by the same saturating first-order rule
as the olfactory door, `rate = 200 * x / (x + K)` Hz, then a current by the
shared isolated-cell inverse `current_for_rate` (Shiu et al. 2024,
doi:10.1038/s41586-024-07763-9), linear below the 10 Hz floor. Reusing that
inverse keeps every sensory door on one model cell.

## 5. What is measured vs. a declared stand-in

**Measured / cited (not adjustable):**
- The set of JO cells and their L/R sides (connectome annotation).
- The functional split into sound (`auditory`) and gravity/wind
  (`wind_gravity`) channels — Kamikouchi 2009 (doi:10.1038/nature07810),
  Yorozu 2009 (doi:10.1038/nature07843).
- That sound is phasic/bidirectional and wind+gravity is tonic/unidirectional
  static deflection (Yorozu 2009), which is why the sound channel is symmetric
  and the wind/gravity channel is rectified per side.
- That the sound channel is tuned to the near-field courtship-song band, ~100-
  400 Hz (Kamikouchi 2009, Yorozu 2009).

**Declared stand-in (uncalibrated; first to replace):**
- The antennal deflection-axis geometry (`LEFT_/RIGHT_ANTENNA_AXIS`): no
  arena-calibrated antenna pose exists here.
- The *shape* of the frequency-tuning curve (Gaussian, best 250 Hz, sigma
  120 Hz). The connectome gives no per-cell best frequency; only the band it
  sits in is measured.
- The transduction gains `g`, `WIND_HALF_SATURATION`, `SOUND_HALF_SATURATION`:
  arbitrary stimulus units, no arena-to-antenna force calibration
  (`GAIN_STATUS` records this).

## 6. Validation

`scripts/validate_antennal_mechanosensation.py` builds the index over the real
graph and prints coverage: 672 JO cells mapped, 114 `auditory` / 475
`wind_gravity` / 65 `grooming`, with the anatomical subgroups. For a level body
with wind from the animal's left and a 250 Hz tone, it drives 342 cells (114
sound on both sides + 228 left wind/gravity; the right side rectifies to zero,
confirming the bilateral asymmetry), and the sound gain is 1.000 at 250 Hz and
0.000 at 5 kHz.
