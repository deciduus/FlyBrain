# Learning to walk: the platform, honestly (2026-09-14)

Three trainers, all with the fly's own body and brain, the incentive defined and the gait not:

1. **Single-fly reward-modulated plasticity** (`scripts/learn_to_walk.py`): the fly's own three-factor rule (pre x post coincidence x octopamine reward-prediction error) on the 147,351 leg premotor synapses; reward = forward motion while upright; a knob-off retention test at the end. Result: the fly moves from its own motor neurons and occasionally lurches forward (best ~8 mm/3 s), but 24 episodes show no upward trend and retention faded. Single-fly credit assignment over 147k synapses from a scalar reward is too high-variance.

2. **Population evolution strategies** (`scripts/evolve_walk.py`): a population of weight-variant flies each generation, reward-weighted ES update of the centre, parallel across workers. More robust in principle; still directionless with a "forward" reward.

3. **Chemotaxis MVE** (`scripts/scent_walk.py`): the fix for shallow reward. A sugar source in the arena; the left (884) and right (1344) antennal receptors are driven by the odor concentration at each side, so the brain gets a directional smell; reward = distance closed to the source while upright; the source moves each generation so the fly must use the smell, not a memorized heading. This is the classic fly chemotaxis assay as the minimum viable environment, and it connects the working olfactory brain to locomotion.

## Honest status

The full organism-learning platform is in place: a measured brain that rests and senses, proven associative smell learning, a physical body, the motor-output map (a leg moves from its own cells), the fly's own reward chemistry (octopamine for the body, dopamine for the mushroom body), three learning drivers, and a chemotaxis environment with a real incentive gradient. Live observability and per-run fly clips are on the dashboard.

What is NOT done: none of the trainers has converged to a gait. The body is unstable (most "forward" is falling), single-fly credit assignment is noisy, and the population runs shown here are 2 generations. Getting a fly to actually walk to the sugar is a training arc: many generations, a stability term in the reward, structured exploration, and likely the deeper incentive layers below.

## The incentive depth to build (user direction)

The reward is currently shallow. The richer, more biological version, which is also expected to train better:
- **Appetitive gradient** (built): approach a smelled sugar source. Extend with taste confirmation on contact.
- **Aversive**: a pain/nociceptive source gives negative reward; approach good, avoid bad.
- **Free energy / active inference**: reward reducing surprise about the sensory gradient, a principled unifying objective.
- **Causal structure**: with a real goal, "which action closed the distance" becomes a learnable cause, not noise.
This scales toward a modeled fly life (food, threats, day/night) -- the environment as a real biological experiment.
