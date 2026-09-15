# Maze puzzle: solvable, but the evolution search cannot learn it (2026-09-15)

Built a detour puzzle (scripts/maze_feed.py): sugar behind a barrier wall; the fly
has 3 antennal wall-feelers (head raycasts, group-masked to the wall) and must route
around the wall's end, then stop and feed (reusing gait + rostrum-lift reach +
feeding-arrest/soft-grip stop + energy budget). Reward = net energy.

## The finding
- **Solvable**: a hand prototype with an explicit "turn away from the blocked side"
  rule detoured to within 1.04 mm of the food; during ES, individual candidates hit
  best reward +4.9 (they solved it).
- **A linear policy cannot represent the detour** (random + hand linear policies ate 0)
  -> switched to an MLP (10->16->3, 227 params).
- **ES on the MLP failed to LEARN it**: over 20 generations the mean stayed ~-2 (flat),
  the trained policy ate 0. ES collapses the episode to one scalar and is sample-
  starved for 227 params + randomized food placement. Occasional good candidates were
  not consolidated into the mean.

## Conclusion
This is the definitive trigger for the learner upgrade (development roadmap item B):
move from episode-summary evolution strategies to a per-step actor-critic (PPO) that
uses the dense per-step energy reward and a value function. The maze is the task that
earns it. Build a numpy PPO (2x64 MLP actor-critic, Gaussian head, GAE, clipped
surrogate; zero new deps) reusing the maze_feed rollout refactored into a per-step
transition generator; keep ES as the baseline for a head-to-head on the same maze.

## Update: PPO built and works, but the maze is a hard-exploration problem
Built a numpy PPO actor-critic (scripts/ppo_feed.py): per-step energy reward + GAE +
clipped surrogate. It runs and LEARNS (reward -3.7 -> -2.2 over 40 iters, exploration
narrows) -- better-behaved than ES. But it did NOT solve the maze. Trace of the trained
greedy policy: the fly walks to ~1 mm short of the wall and STOPS there for the rest of
the episode (never detours, never passes x>3.1, net energy -2.4, ate 0).

Diagnosis: a lazy local optimum. Reaching the food requires a multi-step lateral
detour that temporarily costs movement energy and never gets stumbled upon by Gaussian
exploration; stopping short minimizes cost locally, so the policy settles there. This
is sparse-reward hard exploration, NOT a learner bug -- the actor-critic was necessary
but not sufficient.

Next (do not brute-force more blind runs): add a CURRICULUM and/or exploration help --
e.g. start with the food reachable (no/short wall) and grow the barrier as it succeeds;
or a waypoint/άlong-path shaping that rewards getting to the far side of the wall; or an
exploration bonus (higher entropy / count-based). Keep PPO; the exploration scheme is
the missing piece for maze-scale navigation.

## Update: curriculum built, but the numpy PPO is the bottleneck
Added an incremental curriculum (wall 0.3 -> 1.6, advancing on >=50% feeding). Result:
the curriculum NEVER advanced -- 70 iters all at the easiest wall (0.3 mm), because the
fly fed only 0-2 of 6 episodes even there. So exploration/curriculum is no longer the
issue: the hand-written numpy PPO does not reliably learn even the trivial near-straight
case (it sometimes feeds, so not fully broken).

Likely causes (to debug next, not brute-force): (1) reward SCALE -- per-step energy
deltas are ~0.005-0.03, so advantages and gradients are tiny; try scaling the reward or
normalizing returns/advantages more aggressively. (2) verify the PPO on a NO-WALL
feeding task first (it should match the ES result of a full crop) before trusting it on
the maze -- isolate learner from task. (3) audit the manual backprop / advantage-sign /
clip-mask. Keep the curriculum; it will help once the learner is solid.

Honest state: maze + feelers + curriculum + a runnable numpy actor-critic are all built
and committed; the gate is making the learner reliable, a focused debugging job.

## Update: the numpy PPO does not learn even the trivial case (learner is buggy)
Isolating diagnostic: PPO on NO-wall, food straight ahead, reward scaled x12. Result
over 18 iters: fed 0-2 of 6, net energy ~-1 to -2.5, no upward trend, logstd static.
This is a task ES solves trivially (learn_to_feed: full crop, +5.6). So reward scale is
not the fix and the task is not the problem -- the hand-written PPO does not learn.

Conclusion: the from-scratch numpy actor-critic has an implementation/tuning defect
(candidate causes: policy-gradient/advantage sign or clip-mask logic, value targets not
being fit, learning rate/normalization, or the manual backprop). This is a focused
debugging task -- NOT more training runs, curricula, or exploration bonuses. Options:
(a) carefully audit and unit-test the PPO gradients against finite differences; (b) or
avoid the risk of a hand-rolled RL algo entirely and add a vetted CPU torch/SB3 in a
dedicated env for the learner while keeping the sim in the flygym venv (IPC per episode,
not per step). Until the learner is verified on the no-wall feeding task (must reach a
full crop like ES), the maze stays blocked. Everything else (maze, feelers, curriculum,
sim reuse) is built and correct and will work once the learner is sound.

## Update: hand-rolled PPO exhausted -> use a vetted RL library
Debugged the learner properly. Finite-difference GRADIENT CHECK PASSES (analytic ==
numerical to ~0 error, all layers) -- so there is NO backprop bug. Then tuned: LR
3e-3->6e-3, entropy 0.005->0.01, 40 iters x 8 rollouts (~ES's episode budget), and
input feature normalization (distances /5, gap /0.6). Every version plateaus at ~3/8
feeding with net energy oscillating negative -- while ES + a LINEAR policy solves the
same straight-feeding task to a full crop (+5.6). Correct-but-weak, and tuning did not
close it.

Decision: stop hand-tuning the from-scratch actor-critic; bring in a VETTED RL library
(PyTorch CPU + stable-baselines3), wrap the maze as a Gymnasium env, keep the sim in the
flygym venv. This is a dependency addition (~few hundred MB) and an integration task.
Gate unchanged: the vetted learner must reach a full crop on the NO-WALL feeding task
(matching ES) before the maze + incremental sub-goal shaping.
