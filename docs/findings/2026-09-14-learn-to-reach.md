# Learn to reach: position the body + proboscis-contact the food (2026-09-14)

The fly learned to position itself and touch a food cube with its proboscis. The
skill was learned by evolution strategies, not scripted.

## Setup (declared before the run)
- The proboscis is short: its tip stays ~0.44 mm above the floor even fully
  extended, so it cannot reach ground food alone. The learnable skill is body
  positioning (walk the mouth over the food) + extending to touch. This mirrors
  the biology (Schwarz 2017, "reaching-like behavior").
- Target: a food cube (half-size 0.22 mm, top at mouth height) at a random bearing
  (+/- 0.6 rad) and distance (3-6 mm) in front.
- Policy: linear map, features [forward, lateral, extended] -> actions
  [turn, forward_amp, proboscis_target]; 12 params.
- Reward: closing horizontal mouth-to-food distance + a large bonus for real
  proboscis-tip contact with the cube.
- Optimizer: mirrored-sampling evolution strategies, POP 8, GENS 8, sigma 0.35,
  lr 0.25, 2 placements averaged per candidate.
- Scaffolding (fair to engineer): innate gait, food sense, proboscis motor,
  reward. Learned: the steering + timing policy. No approach/commit rule scripted.

## Result
Average reward rose from 2.6 (gen 0) to 7.2 (gen 7). On a held fixed placement:
- untrained (random policy): reward 4.15, no contact.
- trained: reward 9.91, real proboscis-food contact.
Clips: outputs/walk-learning/clips/20260914T192731Z-reach-{untrained,trained}.mp4.
Trained policy: outputs/walk-learning/reach_theta.npy.

## Honest scope
- Contact is real: the proboscis geom is on its own collision bit with the cube,
  and contact is confirmed from the physics contact list (plus a tip-in-cube
  geometric check). Not a distance proxy for the bonus alone.
- The gait is still the innate CPG stand-in; the brain does not yet drive the
  legs. The learned policy modulates gait amplitude/turn and the proboscis, from
  food-relative features. Next: drive these features from the connectome's own
  smell/sight/taste instead of ground-truth food position, so the loop is closed
  through the brain.
- Single proboscis DOF (haustellum fold). Rostrum lift and labella are not modeled.

## Update: sustained-contact reward fixes the walk-past
The first policy grazed the food while walking through it, because a one-time
contact bonus scored the same as feeding. Reward changed to pay per-window contact
plus a bonus for finishing parked on the food. Retrained (episode 1.6 s, 10 gens):
- mean reward rose from ~3 (gen 0) to 20.5 (gen 9), best 63.7.
- untrained: 4.15, no contact; trained: 32.9, real sustained contact.
- the trained fly walks up, stops, and parks its mouth on the cube (holds contact),
  instead of brushing past. Clips: 20260914T193800Z-reach-{untrained,trained}.mp4.

Rough edge: some training episodes throw MuJoCo QACC instability (NaN/Inf) around
t~1.2-1.6 s, likely the proboscis or body pressing hard into the cube. The recorded
trained clip is stable end-to-end, but the reward can be inflated by an unstable
episode. Fix later: softer proboscis-food contact (solref/solimp), cap the motor
force, or end the episode on instability. Noted, not yet done.
