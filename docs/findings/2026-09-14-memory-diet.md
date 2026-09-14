# Memory diet: shared graph, cached configuration, sparse drive

Engineering note (no neural claim). The parallel probes ran each worker at
several gigabytes of resident memory, so only about five workers fit in 48 GB
while the machine has 32 logical CPUs, and a full sweep left the desktop
sluggish. This records where the memory went and what the diet changed. Every
number below is measured in `.runtime/brain/venv` on the pinned graph
(166,700 neurons, 25.58 M edges); bit-exactness is held by
`tests/test_memory_diet_parity.py`.

## Where the memory went (old path)

- **The graph, decoded per brain.** `NativeBrain(graph.npz)` decoded the 250 MB
  compressed npz into private arrays (`ptr` int64 205 MB, `post` int32 102 MB,
  `weight` float32 102 MB, `ids` and small arrays) for every brain. The driver
  built a fresh brain per job, so this was paid again and again.
- **The dense odor series.** The conditioning driver held one dense current
  vector per bin per cue/peak: `bins x 166,700 x 4 bytes`. Measured at
  763 MB for the two series of the mini plan; the full v10 plan's ten ~3 s
  series come to about 4 GB, held for the worker's whole life.
- **Configuration recompute.** `configure_brain` re-`np.load`ed the npz several
  times and built per-edge temporaries over 25.58 M edges (`np.repeat` source
  ids int64 ~ 200 MB, boolean masks) on every brain.

Measured old-path worker, graph + configuration only (olfactory plan, three
successive brains, apples-to-apples with the new path below): peak RSS
**1925 MB**, peak private (USS) **1898 MB**, and RSS grew 1053 -> 1330 MB across
the three jobs (per-job decode churn). With the dense series and the full plan
this reached the ~4.5 GB/worker that capped the sweep at ~5 workers.

## What the diet changed

1. **Shared, memory-mapped graph** (`flybrain/shared_graph.py`). The graph is
   stored once as uncompressed `.npy` under `.runtime/brain/derived/graph-<sha>/`
   and the read-only arrays (`ptr`, `post`, base `weight`, `ids`, `superclass`)
   are memory-mapped `mmap_mode="r"`, so the OS page cache holds **one** copy for
   every worker. `make_brain` builds a real `NativeBrain` from those arrays
   (mirroring `doom.engine.Brain.__init__` validation and initial state and
   `doom.native.NativeBrain.__init__`, in order) without touching the pinned C++
   or its wrapper; only the mutable `weight` vector is a private per-brain copy
   (~102 MB). Derived copies are verified array-for-array against the source npz
   before publishing.
2. **Cached configuration index sets** (`flybrain/brain_configuration.py`). The
   plan's edge/cell index sets are computed once per (plan, graph, annotations,
   rule source) and cached to `.runtime/brain/derived/config-cache/<sha>.npz`;
   `configure_brain` applies the cached arrays in the original rule order instead
   of recomputing masks over 25.58 M edges. `shared_graph_sha256` lets it key the
   cache without rehashing the npz.
3. **Sparse odor drive** (`flybrain/odor_world.py` `pulse_current_sparse`). The
   series is now `(driven-cell indices, one float32 per bin)`; the driver holds
   it once and reconstructs each bin over the background. Measured **5.4 KB**
   versus the **763 MB** dense form for the mini plan's two series.
4. **Driver** (`scripts/run_conditioning_probe_par.py`). Each worker memory-maps
   the shared graph once and builds every fresh brain from it; the odor pulses
   are computed once in the pool and passed to jobs; workers run at
   `BELOW_NORMAL_PRIORITY_CLASS`; default workers = `cpu_count - 2` capped by
   available RAM / `PER_WORKER_BYTES`. `probe_long_rest.py` and
   `probe_olfactory_route.py` take the same shared graph and lowered priority.

## Measured after the diet

- Graph + configuration only (olfactory plan, three brains): peak RSS **405 MB**,
  private USS **~186 MB**, flat across jobs (no per-job decode churn).
- Full conditioning worker (mini plan: `context` + one train arm + one cue test):
  steady RSS **605 MB** / USS **370 MB**, peak RSS **936 MB** / peak USS
  **701 MB**. The ~410 MB of shared read-only graph pages this worker faults in
  count in RSS but not in USS, because they are shared page cache; the private
  cost per worker is the USS.
- Parity (`tests/test_memory_diet_parity.py`, 1 s ORN_VA6 + background, 200 bins):
  spike counts, configuration records, final weights and final native state all
  **bit-exact** between old and new. Build time 6.41 s -> **0.36 s**; the 1 s run
  itself was 5.36 s (old) vs 8.39 s (new) -- the new run pays one-time page faults
  on the memory-mapped arrays it touches for the first time; across the many
  brains a real worker builds, those pages are already resident.

## How many workers now fit

Private cost is ~0.7 GB peak USS per worker plus a single shared ~0.41 GB graph.
On 48 GB: 24 workers ~ 24 x 0.7 + 0.41 ~ **17 GB**; `cpu_count - 2` = 30 workers
~ 21 GB. Both fit comfortably, meeting the 16-24 target and the ~1.2 GB/worker
budget (0.94 GB peak RSS including shared pages, 0.7 GB private). `PER_WORKER_BYTES`
is set to 800 MB (between measured steady and peak RSS) for the RAM cap.

## Not made exact / left open

- The build is bit-exact; per-run wall time is not identical (the memory-mapped
  arrays add first-touch page faults to a cold worker's first brain, as above).
- The `.npy`/config caches are keyed by content hashes of the graph, annotations
  and rule sources; if any of those change the caches rebuild on first use.
