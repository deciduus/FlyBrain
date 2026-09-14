# Chemotaxis assay: brain-steered approach to a smelled sugar (2026-09-14)

Script `scripts/chemotaxis_assay.py` (FlyGym venv). A real fly experiment, and the first time the connectome brain drives goal-directed behaviour of the body.

Setup: a sugar source in the arena. The left (884) and right (1344) antennal receptors are driven by the odor concentration at each antenna (bilateral, `ANTENNA_HALF` 0.25 mm, `ODOR_SCALE` 10 mm falloff). The calibrated final-lobe brain processes it; its antennal-lobe projection neurons (341 left, 341 right) represent which side smells stronger. The left-minus-right PN difference sets the turn of the walk. The innate stepping is the validated FlyGym walking controller, the stand-in for the genetic ventral-nerve-cord gait a fly is born with (the measured VNC dynamics that would replace it are being sourced, `2026-09-14-leg-cpg-dynamics.md`).

## Result

Distance to the sugar over 8 s (mm): started 27.5, approached monotonically to a closest 13.5, then overshot to ~36 and looped back in to 13.5 again, repeating. The fly steers toward the odor and reaches the source's neighbourhood; it then circles because it has no satiation / arrival-stop behaviour. Net end-distance is not the right metric (it ended mid-lap); the approach (27.5 to 13.5, closed 14 mm, twice) is the signal.

## What this establishes

- The connectome brain drives goal-directed behaviour: it senses a bilateral odor gradient, computes a left-right steering signal from its own projection neurons, and steers the body to the source. Sensing and choosing are the brain's; the innate gait carries it.
- It unifies the working pieces: the calibrated olfactory lobe, bilateral odor input, a lateralized brain readout, and the body, into one closed sensorimotor loop that produces a real behaviour.
- The loop-around-source is a realistic chemotaxis pattern; the missing piece is an arrival/satiation signal (taste on contact, or odor-saturation), which is the natural next behaviour to add.

## Boundaries

- The gait is the FlyGym controller (innate-circuit stand-in), not the connectome's own VNC. Replacing it with the measured VNC rhythm dynamics is the separate walking-strategy arc (`2026-09-14-walk-strategy.md`).
- The steering map (PN left-right difference to CPG turn) is an engineered readout (a controller/decoder), not a traced descending pathway; the brain's computation of the odor side is real, the wiring of that signal to steering is our decoder.

## Next

Add arrival behaviour (taste-on-contact stops the walk), then aversive sources (avoid), then run it as a proper assay: choice between two odors, learned preference (tie to the working conditioning), and the measured VNC gait once its dynamics land.
