# First local MaleCNS neural run

September 13, 2026. The full retained MaleCNS graph now runs in a separate
Windows CPU neural runtime. This is a fixed approximate spiking model driven
by declared synthetic retinal input. The FlyGym walking scene still has its
own procedural controller.

## What actually ran

- Upstream: [DOOMFLY revision 71ecf53](https://github.com/nftechie/doomfly/tree/71ecf53d78eaffaf1a57ed7b0ccf5d458abc9f33), MIT source; official MaleCNS v1.0 data under CC BY 4.0.
- Graph: **166,700 retained neurons**, **25,582,938 directed connection rows**, and **124,177,617 synaptic contacts**. The importer excludes unresolved segments and other objects outside its declared neuronal selection; it retains every connection between selected neurons, including one-contact and self-connections.
- Runtime: separate Python 3.12 environment under `.runtime/brain/venv`, with pinned packages and a project-local Zig 0.14.1 C++ compiler. The upstream `doom/kernel.cpp` equations were unchanged; Windows compilation produces a DLL with recorded source and binary hashes.
- Setup data: three official tables, pinned source archive, normalized graph, and manifests. The connection table is 1,051,241,946 bytes; raw downloads are not committed to this repository.

The initial measured normalization took 30.54 seconds and graph preparation
6.62 seconds. A separate load/1 ms smoke recorded a 0.156-second graph load
and about 306 MiB process RSS. That is a process-memory sample, not peak setup
RAM, a VRAM measurement, or an embodied-service capacity result.

## Recorded trial

Run [`20260913T054331Z-b0d42444`](../outputs/brain-probe/20260913T054331Z-b0d42444/run.json)
recorded **100 ms per condition**, in twenty 5 ms input/observation intervals.
All conditions used the same 0.1 ms internal neural timestep and lamina tonic
drive of 12. The background condition therefore means no retinal luminance,
not no current anywhere in the model.

| Condition | Retinal cells receiving light input | Total spikes | Neurons that spiked | Neural kernel wall time | Observation-loop wall time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Background | 0 | 28,519 | 8,634 | 0.0896 s | 0.1119 s |
| Left input | 1,107 | 40,386 | 9,015 | 0.1109 s | 0.1355 s |
| Right input | 2,228 | 52,815 | 9,477 | 0.0990 s | 0.1347 s |
| Left input, fresh repeat | 1,107 | 40,386 | 9,015 | 0.0971 s | 0.1199 s |

The two source-defined retinal populations have different sizes. These raw
totals show responses to the declared inputs; they do not establish a lateral
preference, natural visual tuning, or behavior. A subset of neurons spiking
does not mean the graph was reduced to that subset.

The repeated left trial produced **identical per-neuron spike arrays**.
Selected initial voltage, conductance, and refractory-array hashes also
matched. Fresh construction is the reset mechanism. No random seed setter,
training update, body action, or game decoder was used.

Kernel time was approximately 0.9–1.1 times real time for these short trials;
the observation loop was approximately 0.74–0.89 times real time. Initialization,
hashing, compressed output, and report generation are separate costs. These
100 ms windows do not establish sustained performance. No deployment resource
cap was imposed; future Ergod constraints remain deferred.

## Verification and inspectable evidence

The independent [six-cell native check](../scripts/runtime_probe/check_brain_kernel.py)
compared the Windows DLL with the upstream reference implementation. Positive
and negative connections produced the expected signed conductance changes;
transmission arrived exactly 18 timesteps later; a refractory target rejected
an incoming event; selected state and spike traces agreed; fresh native
construction reproduced the trace. Results are in
[`brain-kernel-check.json`](../outputs/probe/brain-kernel-check.json).
This checks implementation behavior on a toy graph, not full-brain physiology.

The full run saves [raw spike/input arrays](../outputs/brain-probe/20260913T054331Z-b0d42444/activity.npz),
[exact stimulated IDs](../outputs/brain-probe/20260913T054331Z-b0d42444/stimulated-neurons.json),
source/graph/kernel hashes, a copied setup manifest, and a
[standalone report](../outputs/brain-probe/20260913T054331Z-b0d42444/report.html).
The report was checked in the in-app browser. It displays recorded results,
not continuing neural simulation. Local outputs are ignored by Git; the
repeatable setup and probe sources are tracked.

## Reproduce

From the project root in PowerShell:

```powershell
.\scripts\brain_runtime_setup\setup.ps1
.\scripts\brain_runtime_setup\run_probe.ps1
.\scripts\start_brain_report.ps1
```

Setup verifies cached downloads before reuse. The probe creates a fresh run
directory; the report server exposes only `outputs/brain-probe` on loopback
port 8766. The body viewer remains on port 8765. Neither server connects the
neural experiment to the walking controller.

The next useful extension is a continuously inspectable stimulus loop using
this same graph, followed by a specified biological-response or plasticity
experiment. The [brain-first shortlist](research/brain-first-shortlist.md)
records the candidate mechanisms and their evidence.
