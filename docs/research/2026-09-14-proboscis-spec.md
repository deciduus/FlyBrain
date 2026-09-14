# Proboscis extension interface: anatomy, axis, range (declared)

Declared before using the proboscis in any learning run, per the project's
measured-grounding rule. States what is anatomically grounded and what is a
declared, unmeasured interface parameter.

## Sources (verified)
- Schwarz, Bohra, Liu, Reichert, VijayRaghavan, Pielage (2017). "Motor control of
  Drosophila feeding behavior." eLife 6:e19892. PMID 28211791.
  doi:10.7554/eLife.19892. Full text read (PMC5315463).
- Cording, Shiaelis, Petridi, Middleton, Wilson, Elliott (2017). "Targeted kinase
  inhibition relieves slowness and tremor in a model of LRRK2 Parkinson's disease."
  NPJ Parkinsons Dis 3:34. PMID 29214211. doi:10.1038/s41531-017-0036-y. Abstract.

## What the biology says
Schwarz 2017 shows that a positive gustatory (sugar) stimulus elicits **five
consecutive, partially overlapping movements**, each driven by an identified
motor neuron and muscle:
1. rostrum lifting (MN9, muscle 9),
2. **haustellum extension = "folding down of the haustellum"** (MN2, muscle 2-1),
3. labella extension (MN6),
4. labella spreading (MN8),
5. proboscis retraction (MN1).
The paper frames proboscis extension explicitly as a "reaching-like behavior."
Schwarz 2017 also notes MN2 can extend the haustellum to the left or right side
(a unilateral/aiming component), though the feeding step is a symmetric fold-down.
Cording 2017 gives the reflex arc: sugar-sensing neurons -> command interneurons
-> proboscis motoneurons -> muscle, modulated by one dopaminergic neuron (TH-VUM).

## What our model has, and how honest each part is
- **Segment anatomy and position: grounded.** The NeuroMechFly body is a micro-CT
  scan of a real fly; the rostrum and haustellum are real scanned geoms. In the
  rest pose the rostrum sits forward and below the head and the haustellum is
  tucked under it -- the folded resting proboscis. Not invented.
- **Added joint: one hinge on the haustellum.** Axis along the fly's lateral (y)
  axis, so the motion is a sagittal-plane down-and-forward swing. This models
  **step 2 only (haustellum "folding down")**, the largest visible excursion. It
  is a deliberate single-DOF simplification of the real five-step, multi-segment
  (rostrum + haustellum + labella) sequence. Direction is grounded ("folding
  down"); the reduction to one joint is a declared modeling choice.
- **Range: 0 to 1.4 rad (~80 deg), a declared interface parameter, NOT a measured
  joint angle.** Schwarz 2017 measures event timing and "maximum proboscis
  extension distance," not a haustellum joint angle in degrees, and we found no
  measured Drosophila haustellum-rostrum angle. ~80 deg is chosen to read as a
  near-right-angle fold from tucked to down; it is not fitted to any outcome and
  is not claimed as a measurement. Flagged for replacement if a measured angle
  is found.
- **Drive: grounded in the reflex arc.** The connectome's own gustatory sugar
  neurons firing on tarsal contact open the proboscis (taste -> extension),
  matching the Cording 2017 / Schwarz 2017 arc. It is a motor-driven, physical
  joint (inertia, collision), not a kinematic teleport, so it can later be handed
  to the brain and learned.

## Not modeled yet (honest gaps)
- Rostrum lifting (MN9), labella extension (MN6) and spreading (MN8) are not
  separate joints; only the haustellum fold is actuated.
- The unilateral left/right haustellum aiming (MN2) is not represented.
- No measured joint angle, angular velocity, or extension distance is calibrated;
  the range and motor gains are interface parameters, not fitted values.
