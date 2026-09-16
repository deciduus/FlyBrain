# FlyBrain forward plan: environments, learning stages, infrastructure (2026-09-15)

Laid out ahead of time so the work is deliberate and compounding, not one-off. Three
tracks advance in parallel: ENVIRONMENTS (what the fly faces), LEARNING (how it
improves, up to learn-to-learn), and INFRASTRUCTURE (what makes progress persistent,
observable, and fast). Honest status note: the current "maze" is a SINGLE barrier the
fly detours, not a real maze; the real maze is on this list.

## Foundations already built (build on these)
- Body + MuJoCo sim; sensory doors (smell ORN->PN, sight retina, taste GRNs, touch,
  proprioception; specs for hearing/thermo/hygro); energy/vitals (metabolism, graded
  ingestion, crop satiation); grounded reflexes (feeding-arrest, stop-and-stance,
  rostrum-lift proboscis reach).
- Learners: evolution strategies (baseline) + vetted SB3 PPO (per-step actor-critic);
  curriculum transfer.
- Brain's own learning: measured KC->MBON synaptic plasticity (conditioning) -- real,
  but isolated from behavior so far.
- Infra: Gymnasium env wrapper, parallel envs (6x), persistence (per-level checkpoints
  + resume), live viewer + dashboard.

## Track A — ENVIRONMENTS (the "lab"), roughly increasing difficulty
1. **Barrier detour** (current): one wall between fly and sugar. ~working to wall 1.3.
2. **Real maze**: multiple walls, corridors, dead-ends, branch choices. Needs memory/
   planning (recurrent policy or, later, brain memory) -- a true test, not one detour.
3. **Classic Drosophila assays** (reuse the sensory doors, grounded, cited):
   - Thermotaxis / hygrotaxis preference (settle at ~25 C set-point).
   - Anemotaxis (wind orientation via Johnston's organ).
   - Negative geotaxis / climbing (bang-and-climb).
   - Value-based feeding choice (prefer higher sugar concentration).
   - T-maze appetitive vs aversive olfactory memory (couple conditioning to steering).
   - Bitter gustatory avoidance (aversive taste -> retraction).
4. **Open-field foraging**: patchy food, roaming-vs-dwelling gated by hunger; toward a
   multi-hour "fruit-fly life in captivity."
5. **Multimodal worlds**: the four-sense sugar experiment scaled into richer arenas.

## Track B — LEARNING (toward learn-to-learn)
1. External-policy RL + curriculum. [have]
2. **Brain-in-the-loop senses**: features come from the connectome's own ORN/PN + retina
   + GRN readouts (surrogate first for speed, then real kernel) instead of ground truth.
3. **Online plasticity in the loop**: reward drives the connectome's own KC->MBON
   plasticity while the fly acts -- the brain rewires from experience, RL/curriculum
   become the TEACHER that shapes exposure and hands skills to the brain's weights.
4. **Learn-to-learn**: families of related tasks; measure faster acquisition per new
   task (the real meta-learning test). See [[project-learn-to-learn-direction]].

## Track C — INFRASTRUCTURE (persistent, observable, fast -- non-negotiable)
- **Reusable task framework**: register environments behind one shared wrapper so each
  new assay is a config, not a rewrite.
- **Persistence**: versioned checkpoints + resume (built); extend to the organism's
  learned + plastic state carried across sessions (the "persistent organism" ideal).
  Restarts must always be additive -- never restart-from-scratch. [[feedback-no-shortcuts]]
- **Observability**: live viewer per run (built), persistent progress history
  (maze_progress.jsonl), so problems are caught early and progress is iterative.
- **Efficiency (honest only)**: parallel envs (built); later vectorized brain stepping,
  cached sensory surrogates, GPU where it genuinely helps -- never at the cost of physics
  fidelity or scientific grounding. [[user-flybrain-scientific-bias]]

## Suggested order (each builds on the last)
1. Finish the barrier detour cleanly (full wall), or accept 1.3 and move on.
2. Brain-in-the-loop feeding via the sensory surrogate (Track B2) -- puts the real brain
   in the loop, the biggest principle gap.
3. First lab assay through connectome senses: thermotaxis (Track A3) -- new science,
   reuses the built door.
4. Real maze with a memory-capable policy (Track A2).
5. Online plasticity feeding (Track B3) -- the brain learns during behavior.
6. Learn-to-learn across a task family (Track B4).
7. Flight -- scoped separately (docs/research/2026-09-14-development-roadmap.md), later.

## Design principles (from the owner, binding)
- **Real, not baby.** Implement plan items for real -- real physics, real sensing,
  real learning -- not pretend/toy stand-ins, wherever we can. A stopgap must be named
  as one and slated for the real version.
- **Nothing is inherently good/bad by fiat.** A wall is not "bad": later the fly may
  climb it or fly over it. The fly SENSES surfaces (mechanosensation) and LEARNS what to
  do from consequence (energy, food), rather than us hand-coding penalties/valences. Bump
  = a sense (feel), not a scripted "avoid" reward.
- **Awareness emerges from sense + consequence + learning**, not from programmatic rules.
