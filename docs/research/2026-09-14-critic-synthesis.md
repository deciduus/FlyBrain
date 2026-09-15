# Critic pass on the feeding/reward model (2026-09-14)

Four expert critics (insect metabolism, motor/biomechanics, reward/RL, brain-in-
the-loop) reviewed the learned-feeding model (scripts/learn_to_feed.py). This is
the merged, ranked gap list with a DECISION on every point: closed now (v2),
next, or deferred (with reason). The method -- critic passes closing the biggest
grounded gaps first -- is meant to be repeated and is extensible to every system.

## Addressed now (learn_to_feed v2)

- **[metabolism#1, RL#1/#3, and the owner's own call] No energy state; feeding is
  a point-bonus; movement is free.** CLOSED: v2 carries an internal energy reserve
  E. Per step E drains by a basal metabolic cost + a movement cost proportional to
  actuator work (Sigma ctrl^2), and rises by a graded ingestion rate while truly
  feeding. Reward is per-step homeostatic (keep E up), not additive contact bonuses.
- **[metabolism#2, RL#2] Contact != ingestion; binary feeding.** CLOSED: ingestion
  is a rate applied only during real upright proboscis-food contact, integrated
  over time, saturating as the crop fills. A graze yields almost nothing; dwelling
  and eating yields energy.
- **[metabolism#3] No satiety / meal termination.** CLOSED: a crop-fill variable
  caps ingestion as it fills and suppresses the drive once full.
- **[metabolism#4] Hunger is not a driver / not an input.** CLOSED: E (and crop
  fill) are policy features, so foraging switches on with deficit.
- **[RL#4] Hand-tuned flip/end bonuses.** CLOSED: removed; balance falls out of the
  budget (a topple ends ingestion and costs righting work), no +5/-12 magic numbers.
- **[RL#5] Episode-summary credit assignment / best_h.** CLOSED: reward is a per-
  step return (sum of per-step homeostatic deltas); best_h and the end-bonus gone.
- **[motor#3] Proboscis single hinge; the fake lean does the rostrum-lift's job.**
  CLOSED: added a rostrum-lift DOF (sagittal hinge at the rostrum base) so the
  PROBOSCIS does the vertical reach; the crude crouch/pitch knee-offsets are removed.
- **[motor#4] No load/upright feedback to the learned layer.** CLOSED: body up-axis
  and per-leg load are policy features now.

## Next (needs the connectome kernel in the loop; staged for compute)

- **[brain#1/#2/#3, motor#1] The brain is not in the loop: policy reads ground-truth
  food position and rewards a physics touch; gait/steering are external.** PARTIAL /
  NEXT. Full connectome-in-the-ES-loop is compute-heavy (a 166k-neuron kernel step
  per control window x thousands of rollouts = hours). Plan: (a) first demonstrate a
  single brain-in-the-loop feeding run driving steering from ORN/PN L-R contrast and
  retina bearing and the feeding signal from `sugar` GRN spikes (reuse
  multimodal_sugar's `damping.step_with_current` + motor_map pools); (b) then make the
  learner train against brain readouts, using a cheaper learner or cached/batched
  brain responses. Until then, v2 is honest scaffolding: gait is the innate CPG (NOT
  called learned) and features are ground-truth, explicitly flagged.
- **[brain#4] Learning modifies external weights, not connectome synapses.** DEFERRED
  to the plasticity track (the conditioning finding already shows measured KC->MBON
  plasticity); route the feeding reward there once brain-in-loop lands.
- **[RL#6/#7/#8] Linear policy + ES + fixed episodes.** NEXT: once reward is per-step
  and dense (done in v2), move to a small MLP and a policy-gradient learner, and to
  continuing (non-episodic) life with hunger cycles and randomized initial reserve.

## Deferred with reason (named simplifications, not silent)

- **[motor#2] Body posture should emerge from real ThC/CF/FeTi leg DOFs, not offsets.**
  v2 removes the knee-offset crouch/pitch and moves the vertical reach to the rostrum
  lift, but does not yet learn full multi-joint posture; the CPG still sets stance.
- **[motor#5] No neck articulation.** Not modeled; aiming is body + proboscis only.
- **[motor#6] Tarsal adhesion is a binary phase toggle.** Left as-is.
- **[motor#7] Stepping frequency/speed unvalidated.** Add an emergent-gait report
  (5-12 Hz stepping, ~5-25 mm/s) as a check.
- **[metabolism#6] Digestion/absorption lag.** v2 uses a single crop-fill state; a
  two-compartment crop->absorbed lag is a later refinement.
- **[metabolism#8] Single homeostatic axis (no water/protein).** Named simplification.
- **[brain#7, metabolism#7] Transduction curves and energy units must be declared
  from cited measurement before runs.** Grounding sources located (CAFE intake:
  Diegelmann 2017 JoVE doi:10.3791/55024; hunger signaling: CCHamide-2 Ren 2015
  doi:10.1371/journal.pone.0133017; respirometry for RMR/cost-of-transport to be
  pinned). Exact numbers to be extracted and declared before the v2 result is claimed
  as calibrated; until then v2 rates are declared interface parameters, not fits.

## Order of work
1. v2 energy-budget rebuild (this pass): all "Addressed now" items.
2. Brain-in-the-loop feeding demo (senses + GRN reward) -> then learner against brain.
3. Learner upgrade (MLP + policy gradient) + continual hunger-cycle life.
4. Real-posture motor (leg DOFs, neck, adhesion, gait validation).
5. Ground every rate/curve to cited measurement; declare before claiming calibration.
