# FlyBrain development roadmap — six-agent fan-out synthesis (2026-09-14)

Six research/design agents fanned out on blockers and development areas. This merges
their findings into one prioritized plan with the verified numbers. Method: critics/
scouts → actionables → review, repeated. All citations below were verified by the
agents (title/authors/year/DOI); unverified items are flagged.

## A. Motor realism — fixes the observed glide + leg buzz (DO NEXT, small)
Root cause (agent read of flybrain/controller.py): the CPG phase clock never stops —
drive only shrinks step amplitude, the oscillator keeps cycling at low drive (the
"buzz") and the phase-locked adhesion toggle never anchors the legs (the "glide").
The feeding-arrest reflex zeroes amplitude but leaves the idling oscillator + un-
gripped legs.
Grounded fix: real halting is not amplitude→0. Sapkal/Bidaye 2024 Nature
(doi:10.1038/s41586-024-07854-7) show a walk-OFF pathway (feeding halt) and a brake
pathway (active leg-joint stiffening). **Action: a descending-drive-gated stop/stance
mode** — below an amplitude deadband, freeze CPG phase, hold six-leg stance, force
adhesion on. Fixes buzz + glide together; local to controller.py; the arrest reflex
should trigger it. Validate emergent gait vs Mendes 2013 eLife
(doi:10.7554/eLife.00231) and DeAngelis 2019 eLife (doi:10.7554/eLife.46409): ~5-12 Hz
stepping, stance-duration-controlled speed. Adhesion should become load/behavior-gated
(NeuroMechFly v2, Wang-Chen 2024, doi:10.1038/s41592-024-02497-y); adhesion force stays
a declared parameter (no measured per-leg walking adhesion force found).

## B. Learner upgrade — unblocks continual life (HIGH, no new deps)
ES discards the dense per-step energy reward and is sample-starved (proven by the
failed continual run). **Action: a hand-written numpy PPO actor-critic** (2x64 MLP,
Gaussian continuous head w/ learnable log-std, GAE λ=0.95 γ=0.99, clipped surrogate),
zero new packages (flygym venv has numpy/scipy only; torch deferred). Value function
carries credit across hunger cycles → "eat when hungry, stop when full, re-feed"
becomes trainable. Build as a NEW script (scripts/learn_to_feed_ac.py) reusing _build/
rollout; keep ES as baseline for a head-to-head.

## C. Brain-in-the-loop — biggest principle gap (HIGH, staged; compute is the blocker)
Full connectome in the ES loop ≈ 4 h/run (measured ~4.31 s wall per brain-second,
166,700 cells) — stalls iteration. **Action (staged): a sensor→readout SURROGATE.**
Sweep the brain offline over (bearing, distance, contact) using multimodal_sugar's
drive-assembly + pool readouts; fit a cheap surrogate of (pnL,pnR,visL,visR,sugar);
train the policy against it at physics-only cost; fine-tune the winner with a few true
in-loop rollouts and report the gap. Concrete swaps: bearing ← (pnL−pnR)/(pnL+pnR)
[+ retina L−R]; approach ← (pnL+pnR) magnitude; feeding reward ← sugar GRN spikes
(not a geom test). Keep `gap` as proprioception (no smell analog — honest).

## D. Energy-budget grounding — calibrate the vitals (MEDIUM; numbers in hand)
Verified adult D. melanogaster numbers to replace the declared interface params:
- Resting metabolic rate ≈ 15-17 µW/fly at 25 °C (Hulbert 2004,
  doi:10.1016/j.exger.2004.04.006; Videlier 2020, doi:10.1111/evo.14126). State temp
  (Q10 ≈ 1.8-2.5).
- Sugar ingestion ≈ 300 nL/min; cibarial pump ≈ 6 Hz (Qi 2015,
  doi:10.1186/s13041-015-0179-x; Manzo 2012, doi:10.1073/pnas.1120305109).
- Crop/meal volume ≈ 0.1 µL fed → 0.27 µL after 36 h starvation (Qi 2015); up to
  ~1.7× body mass/day (Deshpande 2014, doi:10.1038/nmeth.2899).
- Cost of transport ≈ 34-38 mL O2/g/km, wide error — walking is "somewhat above rest",
  not a large factor (Berrigan & Partridge 1997, doi:10.1016/s0300-9629(97)00030-3).
- Hunger signals: AKH raises foraging/locomotion on starvation (Pauls 2021,
  doi:10.1016/j.cub.2021.07.002); CCHa2 orexigenic, ccha2 mutants −72% intake
  (Ren 2015, doi:10.1371/journal.pone.0133017; Sano 2015, doi:10.1371/journal.pgen.1005209).
- **Unverified: crop-emptying/digestion time constant** — flag as least-grounded.
Recommendation: anchor scale to RMR ≈15 µW and one crop meal (~16 J/mg sucrose × meal)
buying many minutes of drain; keep digestion timescale explicitly ungrounded.

## E. Next behavioral experiments — new science to build (near-term winners)
Ranked (agent + verified grounding):
1. **Thermotaxis / hygrotaxis preference — BUILD FIRST.** Settle at preferred ~25 °C,
   not chase a gradient. Reuses the built thermo_hygro.py door (Marin 2020,
   doi:10.1016/j.cub.2020.06.028) + the chemotaxis_assay.py bilateral steering bridge +
   multimodal dwell logic. New piece tiny: swap odor door → thermo door, two-spot arena.
2. Anemotaxis (wind via Johnston's organ) — Kamikouchi 2009 (doi:10.1038/nature07810),
   Yorozu 2009 (doi:10.1038/nature07843).
3. Negative geotaxis / climbing — same JO gravity door; needs a wall/tilt.
4. Value-based feeding choice (sugar concentration preference) — reuses feeding+vitals.
5. T-maze appetitive vs aversive olfactory memory (MEDIUM) — couple KC→MBON conditioning
   to steering sign in a two-odor arena.
6. Bitter gustatory avoidance (MEDIUM) — bitter GRN → retraction (Mitri 2009,
   doi:10.1371/journal.pbio.1000147); the aversive US for #5.

## F. Flight — the long-term goal (SCOPED; do NOT start yet)
The locomotion body has NO actuated wings (LEGS_ONLY preset); wing meshes are static.
But the repo already probed a wing-capable FlyBody model (scripts/wing_rig_probe.py):
6 wing hinge DOFs compile on this host — articulation only, zeroed aerodynamics.
Real motor: asynchronous power IFMs + synchronous steering muscles, wingbeat ~200 Hz
(Dickinson & Tu 1997, doi:10.1016/S0300-9629(96)00162-4). Flight-control connectome:
haltere afferents → wing steering (Dhawan 2026, doi:10.1016/j.cub.2025.12.024). MuJoCo
has NO native aerodynamics; the flybody Nature paper (Vaxenburg 2025,
doi:10.1038/s41586-025-09029-4) implements a quasi-steady blade-element aero model —
the reference to reuse. **First step when we get there:** tethered lift-to-weight
measurement with a fixed wingbeat + blade-element aero on the FlyBody rig — the gate
number for whether closed-loop flight is reachable. Blockers: 0.1 ms timestep cost,
bespoke aerodynamics, asset licensing, sensory-honesty (modeled haltere w/ delay/noise),
and the myogenic-resonance mechanism (brain modulates a self-oscillator, not per-cycle).

## Build order
1. Motor stop/stance mode (A) — fixes the glide/buzz the user sees; pairs with arrest.
2. Thermotaxis/hygrotaxis assay (E1) — new behavior, reuses built machinery.
3. PPO learner (B) — then re-enable continual hunger cycles.
4. Brain-in-the-loop surrogate (C) — put the connectome in the feeding loop.
5. Ground the energy budget (D) — calibrate to the verified numbers.
6. Flight (F) — only after the walking/feeding organism is honest; start with tethered lift.
