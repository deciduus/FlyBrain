# GPU kernel: the damped model on the Radeon 8060S with bit-exact parity (2026-09-14)

Deliverables: `flybrain/damped_gpu.py` (`DampingGPU`, same interface as `Damping`), `flybrain/native/kernel_damped.cl` (OpenCL port of `flybrain/native/kernel_damped.cpp`), `tests/test_damped_gpu_parity.py`. `configure_brain` takes `damping_class=DampingGPU`. No scientific change: no parameter, mechanism or default was altered; the CPU kernel source and binary are untouched.

## Route

| route | outcome |
|---|---|
| (1a) torch-directml 0.2.5 on torch 2.4.1+cpu | Installs and runs dense ops on the 8060S, but `aten::index_add.out` (the scatter every delivery needs) falls back to the CPU with a warning, and DirectML has no custom-kernel path. The kernel's semantics are an ordered event loop (lazy per-cell evolution, delivery order, active-list order); torch ops cannot reproduce that order, so parity would be impossible by construction. Not used. |
| (1b) ROCm-on-Windows PyTorch | `pip index versions torch --index-url https://rocm.nightlies.amd.com/v2/gfx1151/` lists nightly wheels compatible with this interpreter (2.9.1/2.10.0+rocm7.1x); the official `download.pytorch.org/whl/rocm6.2` index has no Windows wheel ("No matching distribution found for torch"). Not pursued: the same custom-kernel objection as (1a) applies, and the wheel is a multi-GB nightly. |
| (2) pyopencl 2026.1.4 on the AMD OpenCL runtime of the Radeon driver (32.0.23033.5002) | Works out of the box: platform "AMD Accelerated Parallel Processing" OpenCL 2.1, device gfx1151, 20 compute units, 40,689 MB, OpenCL C 2.0, fp64, 64-bit atomics, correctly rounded fp32 divide/sqrt, denormals. **Chosen.** |
| (3) Vulkan compute | Not needed. |

## What "bit-exact" required

The CPU binary (`libneural_damped.dll`, built by zig/clang for the native CPU) does not compute the source expressions literally; the GPU port reproduces the binary, not the source text:

1. Fused multiply-adds. The disassembly (capstone) contains 19 `vfmadd`/`vfnmadd` instructions, all in the kernel: the membrane update (`fma(v+52, a, -52)`, `fma(current, 1-a, .)`), adaptation (`fma(-(a-w), adapt*cw, .)`), slow current (`fma(g2*cs, a-s2, .)`), the conductance branch (`fma(G, E, current-52)`, base, `fma(v-vinf, ac, .)`), the gap-current chain (`total = fma(v_j - v_i, coef, total)` in edge order), slow deliveries (`g = fma(wx, 1-f, g)`, `g2 = fma(wx, f, g2)`), resource recovery (`fma(-(1-x), e, 1)`), and the presynaptic trace (`fma(t1, ed, delivered)`). The OpenCL source writes `fma()` at exactly these sites and compiles with `#pragma OPENCL FP_CONTRACT OFF` so nothing else fuses.
2. `expf`. The binary inlines musl's single-precision `expf` (FreeBSD lineage: `k = invln2*x + half[sign]`, `hi = x - k*ln2hi`, two-term polynomial, `scalbnf`); it imports only `powf` and `lroundf` from the UCRT. The same algorithm is implemented in the kernel (`expf_musl`) and used for the 4 x 1024 decay tables, `er`/`ed`, the conductance relaxation `exp(-dt d (1+G)/20)` and resource recovery.
3. Division is correctly rounded on both sides (`-cl-fp32-correctly-rounded-divide-sqrt`); denormals are kept (no `-cl-denorms-are-zero`).
4. UCRT `powf(ratio, 1.5f)` in the presynaptic factor is the one primitive that cannot be reproduced: it is not correctly rounded (274 of 3,000,000 samples in [0, 30] are 1 ulp below the correctly rounded value; `x*sqrt(x)` in double, rounded, equals the correctly rounded value on all 3,000,000). The kernel computes `x*sqrt(x)` in double, logs the ratio and the value used for every tick, and the host checks all 50 ticks against UCRT `powf` after each bin. On a mismatch the bin is restored from a device-side snapshot and replayed with the UCRT value (`f_override`), so the result is exactly the CPU's. In the 2 s parity run 2 of 20,044 ticks needed this (rate 1.0e-4, matching the sample estimate).
5. Event order. Per tick the CPU evolves cells lazily in a fixed sequence (coupled cells, conductance cells, graded cells and their targets, the active list, delivery targets), awakens cells in a fixed order onto the active list, queues spikes in active-list order and accumulates deliveries into `g`/`g2` in queue-then-edge order. The port keeps all of it: one persistent 256-lane work-group runs the whole bin with barriers between phases; the active list is compacted stably with work-group scans; delivery targets are claimed with `atom_max` on `last` so each cell is evolved once per tick; awakening order is recovered with a per-cell 64-bit key (epoch, position) and a scan in position order; same-tick deliveries to one target are chained per target and applied sorted by their flat (queue, edge) index. Graded rows are applied directly (targets are unique within a CSR row; rows in cell order).

## Parity result

`tests/test_damped_gpu_parity.py`: `benchmarks/olfactory-route-rest-graded.json` through `configure_brain`, ORN_VA6 pulse (onset 500 ms, 1000 ms, tail 500 ms, peak 68 Hz) plus the declared spontaneous background, 400 bins of 5 ms.

- 166,700 cells x 400 bins: every per-bin per-cell spike count equal (209,915 spikes; max absolute difference 0; declared tolerance `SPIKE_TOLERANCE = 0`).
- Final state equal bit for bit: v, g, g2, refractory, last, adapt, resource, gap_current, active flags, the active list itself (order included), queue counts, ln_trace.
- Synthetic harness (3,000-cell random graph, every mechanism separately and all together, full-state comparison after every bin; and a 2,000-cell, degree-200 stress run with 370 spikes per bin, 1 powf replay): all equal.

## Speed

Same brain, same 2 s input, wall time of `step_with_current` per simulated second (400 bins of 5 ms; the GPU number includes the launch, the counts read-back, the powf check and the bin snapshot).

| condition | CPU `Damping` | GPU `DampingGPU` | ratio |
|---|---|---|---|
| machine otherwise idle (first parity run, kernel before the phase restructure) | 4.31 s | 6.69 s | GPU 1.55x slower |
| final kernel, measured while the same four other runs were active (profile: 20.4 ms kernel + 2.9 ms host per 5 ms bin = 23.3 ms) | not measured idle | 4.66 s | see next row |
| four other full-graph runs on the machine (46 percent CPU load), interleaved 50-bin chunks so both see the same load | 9.29 s | 4.33 s | GPU 2.1x faster |

The GPU's own time barely depends on the machine load (4.33 to 4.66 s per simulated second in every run), so on an idle machine the final kernel is at best on a par with the CPU kernel (4.31 s): the GPU route is not faster than the CPU kernel for this sparse workload. The measured gain is that the GPU is immune to the CPU contention of parallel runs (four other full-graph runs doubled the CPU kernel's time to 9.29 s), which is the situation the conditioning probes are in when several run at once. An idle-machine measurement of the final kernel is still owed; run `tests/test_damped_gpu_parity.py` on a quiet machine to get it.

Per-phase profile of the final GPU kernel (`FLYBRAIN_GPU_PROFILE=1`, realtime counter read by lane 0 at every barrier, ms per 5 ms bin, 200 bins spanning rest and odor; 20.4 ms total):

| phase | ms/bin | share |
|---|---|---|
| coupled and conductance cells settle | 0.65 | 3 |
| coupling currents (gather + 823 fma chains, up to 270 edges) | 3.07 | 15 |
| graded rows (2 APL cells, 2,913 + 2,932 targets every tick) | 2.66 | 13 |
| append awakenings in CPU order (phase A) | 1.80 | 9 |
| active list (7,000 to 11,500 entries): evolve, threshold, stable compaction | 5.56 | 27 |
| spike deliveries: offsets, settle targets, link, apply | 4.61 | 23 |
| resets, append (phase B), next trace | 1.30 | 6 |
| end-of-bin sweep over all 166,700 cells | 0.7 | 3 |

Why it is not faster: the work per tick is a few thousand cell updates spread over about 11 barrier-separated phases, and each phase is a chain of 2 to 4 dependent global-memory accesses (about 1.5 to 2 us each on this APU) plus a work-group scan; a 3,000-cell synthetic graph already costs 3.1 ms of kernel time per bin, the fixed per-tick cost (about 60 us per tick). One work-group (the device maximum is 256 lanes) is what makes the ordering exact with one launch per bin; it leaves 19 of 20 compute units idle. Batching 8 entries per lane spilled registers and was slower (28.5 ms per bin) than 2 per lane (23.3 ms); 4 gave 21.1 on the rest period only. Multiple work-groups would need a software global barrier (not guaranteed by OpenCL; a hang trips the Windows GPU timeout) and trade lane parallelism for barrier latency; not attempted.

## Deviations from the CPU kernel (complete list)

| deviation | effect | bound |
|---|---|---|
| `powf(ratio, 1.5f)` computed as double `x*sqrt(x)` on the device | 1-ulp difference in the presynaptic factor on ~1e-4 of ticks | verified against UCRT every tick; replayed with the UCRT value, so the delivered state is identical (2 replays in 20,044 ticks) |
| `d >= 1024` fallback in evolve uses the device `expf_musl` instead of the CPU's inlined copy | same algorithm, same float operations | never reached: the end-of-bin sweep bounds `d` by the bin length (50 ticks) |
| per-cell evolution happens once per tick on the device (atomic claim) where the CPU calls `evolve` repeatedly with the same `now` | none: the CPU's repeated calls return immediately after the first | exact |
| `refractory` stored as a copy after the batched evolve even when unchanged | none | exact |
| state lives on the device between bins; `sync_to_host()` copies it back into `brain.*` and the damping arrays; every `set_*` after stepping pulls the state, applies the CPU method, and re-uploads | none | exact (tested through `configure_brain` and the synthetic set_* sequences) |
| `brain.weight` is copied to the device at the first step (or after `refresh_graph()`); in-place weight edits after that are not seen until `refresh_graph()` | none for the probes, which set weights before the first step; a plasticity rule that edits weights between bins must call `refresh_graph()` | documented |

## Next decision

The GPU kernel is a validated, bit-exact second implementation, not a faster one on an idle machine. Where it pays is concurrency: one work-group per brain leaves 19 compute units for other brains, so several conditioning arms could run at once on the GPU without slowing each other the way parallel CPU runs do (9.29 versus 4.31 s per simulated second above). That is a separate change (a multi-brain launcher); the model is untouched either way.

Tools added to the venv for this work: pyopencl (the route), torch/torch-directml (route 1a, kept for the record), pefile and capstone (disassembly of the CPU binary).
