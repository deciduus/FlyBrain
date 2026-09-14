# The sugar experiment, reproduced: smell finds, taste feeds (2026-09-14)

Script `scripts/sugar_experiment.py`. Output clip `outputs/walk-learning/clips/20260914T173336Z-sugar.mp4`. The classic fly chemotaxis-plus-feeding assay, driven by the connectome's own senses.

## The loop, per 20 ms window

1. A sugar source sits at 26 mm, ahead and to one side. The left (884) and right (1344) antennal receptors are driven by the odor concentration at each antenna (bilateral, distance falloff).
2. The calibrated brain processes it; its antennal-lobe projection neurons (341 L, 341 R) represent which side smells stronger. That left-right difference steers the walk (chemotaxis).
3. As the fly nears the source it slows and straightens (near the source both antennae smell the same, so the turn signal is damped and it commits forward).
4. Within the sugar drop's reach (9 mm), the brain's 23 gustatory sugar neurons (type LB3c) are activated: taste.
5. Taste latches satiation: the walk drive goes to zero and the fly stays to feed.

## Result

The fly walked in from 26 mm, tasted the sugar at 1.82 s, and stopped to feed (fed = found + tasted + stayed = True). Smell to find, taste to confirm and stop, two senses converged, all through the connectome's own sensory neurons.

## What is real vs scaffolding

- Real (connectome): the odor is sensed by the real antennal receptors; the real antennal lobe and projection neurons compute odor side; the real gustatory sugar neurons register taste.
- Scaffolding (declared): the odor and taste interfaces (concentration to receptor current), the projection-neuron-to-turn decoder, the innate stepping (FlyGym controller stand-in for the ventral-nerve-cord gait), and the satiation gate.

## Toward full multimodal convergence

Sense interfaces now built and grounded (this session's fan-out): proprioception (`flybrain/proprioception.py`, 404 leg sensors, Mamiya 2018 / Zill 2018), vision (`flybrain/visual_target.py`, 3,335 photoreceptors, clean left/right target flip), hearing (`flybrain/antennal_mechanosensation.py`, 672 Johnston's-organ cells, Kamikouchi 2009 / Yorozu 2009), temperature/humidity (pending). Next: add the visual target and tarsal touch to this same assay so sight and touch converge on the sugar alongside smell and taste, then swap the innate gait for the measured ventral-nerve-cord oscillator.
