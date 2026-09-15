# Energy-budget feeding: efficient committed feeding emerges (2026-09-14)

learn_to_feed v2 replaced the contact-bonus reward with an internal energy budget
(critic pass, docs/research/2026-09-14-critic-synthesis.md). Behavior improved
qualitatively: the fly now commits.

## What changed
Internal reserve E drains each step by basal metabolism + movement cost (actuator
effort), and rises only while really, upright-ly feeding, by a graded ingestion
rate that saturates as a crop fills. Reward = net energy over the episode (per-step
homeostatic), no contact bonuses. Hunger, crop fill, and uprightness are features.

## Result (ES, 12 gens)
- mean net-energy -2.31 -> -0.38; best -1.26 -> ~4.67.
- untrained: net-energy -0.34, ate 0.58 (slowly starves).
- trained: net-energy +4.36, ate 4.68 (thrives).

## Verified trajectory (whole episode, not a snapshot)
- 0.0-0.7 s: walks straight to food, distance 4.3->0.7 mm, upright (up_z ~1.0),
  slowing on arrival.
- 0.7 s on: stops at the food, speed ~0, stays put (NO circling).
- 1.0 s on: eats continuously; crop 0->4.6, E climbs 9.5->13.4; upright 0.99 throughout.
Clip: outputs/walk-learning/clips/20260914T210915Z-feed-trained.mp4.

## Honest scope
- The 2.4 s episode ends before the crop fills to capacity (4.6/6), so full
  satiation-driven stopping is not yet shown (intake does taper as the crop fills);
  a longer/continuing episode would show meal termination.
- Still outside the loop: the connectome brain (features are ground-truth food
  geometry); gait is the innate CPG; the vertical reach uses a capped learned body
  lean (rostrum-lift joint deferred). Energy units are declared interface params
  pending grounding to respirometry / CAFE intake.
- Next critic round reviews this result; then close the next actionables (brain-in-
  the-loop senses + GRN reward; per-step learner; continuing hunger-cycle life).

## Update: real proboscis reach (rostrum-lift) replaces the fake crouch
The knee-crouch that faked the vertical reach clipped the hind leg into the body and
coupled reach to posture (shrinking it to stop clipping killed feeding). Fixed with
anatomy: a rostrum-lift joint (Schwarz 2017 step 1) + haustellum fold drop the distal
proboscis to ~0.41 mm while the body stays upright at full height -- no crouch, no
clipping. Corrected the joint's downward direction and damped/softened the motors for
stability. Retrained (rostrum-lift, energy budget): trained +3.50 net energy, ate 3.68;
untrained 0. Verified trajectory: body up-axis 0.99-1.0 throughout, base z ~1.04 (full
height), rostrum-lift ~-0.52 rad doing the reach, 43 eating windows, E 10->12.5. Clip:
20260914T223334Z-feed-trained.mp4, proof rostrum_feed_proof.png.

## Update: feeding-arrest + soft stop (fixes glide + buzz, verified whole-run)
User caught the trained fly gliding past the food and the legs buzzing at low drive.
Root cause (motor scout): the CPG phase clock never stops, so at low drive legs keep
cycling (buzz) and never anchor (coast). Grounded in Sapkal/Bidaye 2024 walk-OFF/brake
(doi:10.1038/s41586-024-07854-7).
- Feeding-arrest reflex (sucrose arrests locomotion): food contact fades walk drive to
  0 -> fly stops and holds. Trained eats a full crop (6.2), net energy +5.6.
- Stop mode: first tried a rigid frozen-pose + all-grip (knee 0.09 rad) -- too rigid
  per user. Also tried an amplitude-gated CPG phase in controller.py -- FAILED (removed
  the gait's active stance-keeping, increased sag), reverted. Settled on SOFT grip-only:
  below a walk-drive deadband, grip all legs; legs keep natural motion.
- Verified whole-run (soft grip): drift-while-feeding 0.08 mm, upright 0.99, 108 eating
  windows, knee motion 0.52 rad (natural, not locked). One transient speed blip in the
  first-contact window before arrest engages. Clip 20260914T235549Z-feed-trained.mp4.
Honest limit: a true no-grip stance settle needs a real leg-DOF stance controller
(roadmap motor item), not built here.
