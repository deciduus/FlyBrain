# Multimodal sugar assay with real tarsal contact (2026-09-14)

The classic sugar assay, now with four senses and a **physical** touch.

## What runs
`scripts/multimodal_sugar.py` in the FlyGym venv. A pile of small white sugar
crystals sits in the arena. The fly uses four senses at once:

- **Smell**: bilateral ORNs -> antennal-lobe PNs, left/right difference steers.
- **Sight**: `VisualTargetField` drives the retina by bearing to the sugar;
  retina left/right adds to steering.
- **Touch**: leg tactile neurons fire on a *real* collision between a tarsus
  geom and a sugar-grain geom (MuJoCo contact pair), not a distance radius.
- **Taste**: 23 gustatory sugar neurons fire on that same contact; the taste
  latches satiation and the walk stops for good.

## The fix that mattered
Tarsi only get contact pairs against geoms registered in `world.ground_geoms`.
Each sugar grain is appended there (`world.ground_geoms.append(gm)`), so FlyGym
builds tarsus<->sugar contact pairs. Before this, the body could be 0.6 mm away
and register nothing. After: `tarsus_touches_sugar()` reads `d.contact` directly.

## Result
`senses converged: ['smell','sight','touch','taste'] | closest 3.0 mm |
tasted 2.0 s | fed True`. Clip:
`outputs/walk-learning/clips/20260914T180537Z-multimodal.mp4`.

## Honest scope
- The gait is still the innate CPG stand-in (validated walking controller).
  The brain does sensing, steering, and the taste-stop; the legs are carried.
- Touch is a real physical collision now, not an extra radius. Correct.
- The sugar is a real collidable object with its own geoms and material.

## Update: true full-body collision + bodily awareness
Shrinking the grains so the body cleared them was a cheat, not real physics.
The honest cause of clipping: every fly geom has collision masks of zero, and
FlyGym enables contact only for the body parts named in the preset, via explicit
contact *pairs* with ground geoms. `TIBIA_TARSUS_ONLY` paired only the feet, so
the body had no collision with the sugar and slid through.

Fix: `ContactBodiesPreset.ALL`, so every segment gets real contact pairs with the
ground geoms (the sugar grains included). The whole body now physically collides
with the sugar -- a true digital-twin collision. This opens real world
interaction (it could learn to climb a pile; matters for future flight) and a new
bodily feeling ("my abdomen bumped something").

Bodily awareness wired in: `FlyGymBodyAfferentReader` + `BodyAfferentMap` turn the
real MuJoCo leg state and contact forces into proprioceptor current each control
window -- chordotonal (femur-tibia angle + velocity, Mamiya 2018), campaniform
(leg load, Zill), and leg tactile bristles. The hand-injected touch current was
removed; touch is now force-grounded. Senses converged:
`['smell','sight','body','touch','taste']`, fed=True. Clip:
`outputs/walk-learning/clips/20260914T181917Z-multimodal.mp4`.

Known rough edge: `current_for_rate` can overflow for a proprioceptor drive near
the rate ceiling; those cells are zeroed for that step via `nan_to_num`. A proper
fix is to clamp the rate below the map's singular current. Noted, not yet done.
