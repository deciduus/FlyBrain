# Learn to feed: approach + lean + lower + extend for REAL contact (2026-09-14)

The fly learned the whole feeding act and made GENUINE physical proboscis-food
contact -- verified by the physics contact pair and by eye, not a proximity proxy.

## Why this replaces learn-to-reach
learn_to_reach counted a massless-tip-in-cube proximity as "contact." Instrumenting
the trained policy showed it actually overshot the food and the real physics contact
pair never fired: it grazed a proximity zone, it did not touch. Two fixes:
1. Proboscis collision is enabled in the model spec (before compile); enabling it on
   the compiled model gave no contact (the mesh had no collision representation).
2. Reward counts ONLY the real physics contact pair between a proboscis geom and the
   food. No proximity term.

## The body must do the work
A standing fly's proboscis (rostrum geom) sits ~0.86 mm up and cannot reach floor
food. Confirmed a pitched/lowered fly brings the rostrum to ~0.51 mm and makes real
contact. So the policy was given crouch and pitch controls (offsets on the six knee
joints; front-vs-hind split for pitch) and had to LEARN to approach, orient, lean,
lower, and extend. Food is a mound (top ~0.6 mm) so a real but achievable lean is
required.

## Setup (declared)
- Policy: linear, features [forward, lateral, extended, rostrum_gap] -> actions
  [turn, forward_amp, proboscis, crouch, pitch]; 25 params.
- Reward: closing rostrum-to-food horizontal distance + 2*(real contact windows) +
  5 if ending in contact. Contact = physics pair only.
- ES: POP 10, GENS 12, sigma 0.35, lr 0.25, 2 placements averaged.

## Result
- Mean reward 3.4 (gen 0) -> 13.9 (gen 10). Untrained: reward 4.77, 0 real contacts.
  Trained: reward 24.9, 10 real-contact windows.
- Instrumented trained run: first real contact at 0.44 s in, rostrum lowered from
  0.86 to 0.61 mm, body from 1.16 to 0.95 mm, within 0.38 mm of the food. It learned
  its own posture (modest crouch, slight pitch). Proof frame + clips:
  outputs/walk-learning/clips/feed_contact_proof.png and 20260914T200839Z-feed-*.mp4.
  Policy: outputs/walk-learning/feed_theta.npy.

## Honest scope
- Contact is real (physics pair). The lean is real leg motion (knee offsets), not a
  teleport.
- Gait is still the innate CPG; crouch/pitch are added scaffolding the fly learns to
  use. The brain does not yet drive the legs.
- Single proboscis DOF; no ingestion/consumption yet. Next: consumption feeding an
  internal energy state, with hunger as the driver (see project-homeostatic-drive).

## Update: feed without falling over
The first trained policy lunged into the food and toppled (it optimized contact
regardless of balance). Reward changed: a touch counts only while upright (body
up-axis z > 0.6), ending flipped costs -12, and crouch/pitch caps were lowered
(0.7 / 0.5). Retrained: mean reward -3.5 (gen 0) -> 10 (gen 10). Instrumented
trained run: 8 upright contacts, body up-axis never below 0.92, ends at 0.99 (fully
standing). It leans in, touches, and stays on all six legs. Proof: clips
20260914T202552Z-feed-*.mp4 and feed2_contact_proof.png.
