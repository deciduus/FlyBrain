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
