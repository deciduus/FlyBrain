# Exact neural continuation across processes

The fixed NativeBrain can now save its dynamic neural state and continue in a
fresh process with the same subsequent spike counts and final state. This is
external persistence for the neural simulator. It does not establish learned
memory or continuation of the body, decoder or environment.

## Evidence

- [Canonical run](../../outputs/neural-checkpoint/20260913T083518249312Z-bfe451a6/result.json)
- [Independent repeat](../../outputs/neural-checkpoint/20260913T083551684341Z-b95ea4b0/result.json)
- [Implementation](../../flybrain/neural_checkpoint.py)
- [Reproduction probe](../../scripts/probe_neural_checkpoint.py)

Both runs used the full retained graph: 166,700 neurons, 25,582,938 edges and
3,335 retinal inputs. Capture and resume ran in distinct child processes with
distinct process IDs, separate from the parent. Each fresh brain received eight
changing, spatially uniform luminance inputs of 5 ms each. The checkpoint was
saved at 40 ms, with delayed spike events still present in 18 queue slots.
The uninterrupted branch then received eight further 5 ms inputs. A fresh
process restored the checkpoint and received that same suffix.

For every suffix input, exact full-cell spike-count hashes, counts and simulated
times matched. At 80 ms, every saved mutable-state array and scalar matched
exactly. The separate independent run reproduced those results. Graph, source,
kernel binary, module and stimulus identities were checked. Each run preserves
its input schedule, capture/resume records, raw file hash and checkpoint in a
unique directory; earlier attempts remain available.

This is a short exact-continuation check for this native build and protocol.
It does not prove indefinite stability, cross-platform numerical equivalence or
compatibility with a future engine/plasticity revision.

## Persistence boundary

The versioned checkpoint preserves voltage, synaptic state, refractory counters,
current and previous drive, delayed-event queue and counts, current spike
counts, luminance-filter state, active-cell arrays/flags, lazy-update clocks,
the global cursor, simulated time and cumulative spike count. Fixed graph
arrays, weights, source files and native binary participate in identity checks.

The loader checks schema, identity, array types/shapes/hashes, finite values,
queue and active-set consistency, and clock invariants before mutating the
destination. The saver validates state and publishes exclusively to a new
path. Existing checkpoints cannot be silently replaced. Loading uses NPZ
without pickle.

Focused tests cover pending-event continuation and rejection of incompatible
graph identity, corrupted arrays and invalid source state. In tested rejection
cases the destination state remains unchanged. The full native probe supplies
the actual-model continuation evidence separately from the small test model.

## What this unlocks and what remains

This boundary gives future conditioning experiments a reproducible way to
retain or deliberately erase neural state. It can distinguish a reset from
continued dynamics. Learned parameter persistence requires an explicit future
format and experiment; this checkpoint treats weights as fixed identity.

The next organism-persistence layer must include decoder smoothing, body
physics, gait/controller state, sensory/environment state and a common clock.
The current observatory does not expose this neural-only checkpoint as a
whole-organism save button. Resume must not start a fresh body and describe the
result as uninterrupted embodiment.

The [organism goal](../organism-goal.md) keeps learned retention and transfer as
separate requirements. The [anatomical architecture](../anatomical-architecture.md)
keeps the source of adaptive choices distinct from the surrounding interface.
