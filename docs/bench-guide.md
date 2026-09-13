# Local experiment bench

September 12, 2026. The bench separates experiment execution from storage, comparisons, and research notes. Its first experiment is the existing controller intervention, extracted without adding a new controller or learning rule. Future experiments can use different bodies, neural models, inference methods, or environments through the same record format.

## Run a declared experiment

From the project directory in PowerShell, validate a plan before running it:

```powershell
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench validate benchmarks/controller-smoke.json
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench run benchmarks/controller-smoke.json
```

Validation resolves defaults and rejects unknown parameters, duplicate JSON keys, non-finite numbers, and invalid experiment settings. It does not initialize physics. Each execution prints a new directory under `outputs/bench`; rerunning a plan creates another attempt.

Two plans are supplied:

| Plan | Work | Purpose |
| --- | --- | --- |
| [controller-smoke.json](../benchmarks/controller-smoke.json) | Five trials, one seed, 0.65 simulated seconds each | Exercise the pipeline and its technical checks. The short response window is not an efficacy benchmark. |
| [controller-reference.json](../benchmarks/controller-reference.json) | Thirteen trials, three seeds, 1.5 simulated seconds each | Replicate the previously measured 2-by-2 controller/push experiment, including a repeated sham trial. |

```powershell
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench run benchmarks/controller-reference.json
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench list
```

Use `--output-root PATH` on `run` and `list` for a separate collection. Keep that directory dedicated to bench attempts. These headless runs use CPU physics and run independently of the viewer. Execute one suite at a time when measuring performance; the running viewer and other applications can affect wall-clock measurements.

The local viewer's **Recorded runs** panel reads the default `outputs/bench` collection, showing the latest four attempts, execution status, trial count, technical checks, and research-note count. It refreshes approximately every five seconds. **Open saved report** displays the original report with the latest ten appended notes. Custom output roots remain available through the CLI. The browser panel does not run experiments or treat the live session as recorded evidence.

The earlier `scripts/runtime_probe/probe_controller_interventions.py` command remains a wrapper for the reference plan. It now writes a unique bench attempt. The historical `outputs/probe/controller_interventions.json` is retained as the original evidence.

## What an attempt retains

| Artifact | Contents |
| --- | --- |
| `submitted-plan.json` | Exact submitted plan bytes. |
| `resolved-plan.json` | Explicit experiment parameters, research rationale, and experiment version. |
| `manifest.json` | Run identity, execution status, trial count, plan hashes, source hashes, package versions, and platform metadata. |
| `trials/0001.json`, etc. | One raw record per completed trial, including measurements and sampled trajectories for the current experiment. |
| `events.jsonl` | Start, saved-trial, completion/failure/interruption, and note events. |
| `results.json` | Experiment-supplied validation and analysis after successful execution. |
| `report.md` | Readable question, assumptions, configuration, checks, effects, and interpretation status. |
| `notes/*.json` | Separately appended researcher interpretations and next decisions. |

Trials are saved as they finish. A later exception retains completed records and marks the attempt failed; Ctrl+C is recorded as interrupted when Python can handle it. A hard process kill can leave a running or incomplete record. Listing makes missing/unreadable manifests visible instead of treating those directories as successful or hiding them. Invalid plans are rejected before an attempt is created.

`completed` means the experiment returned analysis successfully. For the current plugin, failed technical checks raise an error. This status does not mean a biological hypothesis succeeded: a valid mixed or null result is a completed experiment.

The bench itself uses no additional runtime dependencies. Source hashes cover project Python files and the experiment module, including uncommitted changes; the Git revision and dirty state provide context. These fingerprints are not a full environment archive. They do not copy source, downloaded meshes, dependency source, data, or weights, and do not establish identical hardware or licenses. Preserve those separately before claiming full reproducibility or distributing a chosen stack. Generated runs are local and Git-ignored; reviewed findings belong in [the findings record](findings/README.md).

## Compare and interpret

Replace the two paths below with completed attempt directories printed by `run`:

```powershell
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench compare 'outputs/bench/RUN_A' 'outputs/bench/RUN_B'
```

Comparison reports status, experiment/version, parameter differences, source differences, and shared numeric effects. Changed seeds, force settings, or measurement windows make a comparison exploratory. Matching parameters alone do not establish that implementations, assets, dependencies, or hardware were identical. Different experiment versions and incomplete attempts do not receive metric comparisons. The tool reports differences without selecting a scientifically preferred controller.

For this controller experiment, the meaningful analysis is the paired push-minus-sham effect within each seed and controller, followed by the full-minus-ablated difference in those effects. This is distinct from subtracting two unrelated runs. See the [controller protocol](controller-research.md) for units, manipulation checks, and limits.

Save a finding as JSON with these fields, filling in actual run evidence:

```json
{
  "schema": "flybrain.bench.note.v1",
  "observation": "State the measurement, conditions, units, and validation result.",
  "interpretation": "State what that observation supports and the alternatives still open.",
  "limitations": ["State limits specific to this inference."],
  "next_action": "State the next discriminating experiment or decision.",
  "claim_scope": "simulation_mechanism"
}
```

```powershell
.\.runtime\flygym\Scripts\python.exe -m flybrain.bench note 'outputs/bench/RUN_A' --file 'my-finding.json'
```

Each call adds a new note and event without changing trial measurements or results. A revised interpretation gets a new note referencing the earlier one. The generated report remains an initial record; read appended notes for later interpretation. This is an append-only application convention, not tamper-proof storage.

## Add another experiment

Add a module under `flybrain/bench/experiments` with the [experiment contract](../flybrain/bench/contracts.py):

- `EXPERIMENT_ID` and `EXPERIMENT_VERSION` identify its semantics.
- `validate_parameters(parameters)` returns fully explicit JSON parameters and rejects unsupported settings before simulation starts.
- `run(parameters, record_trial)` saves each completed trial through the supplied callback, then returns a JSON analysis object. Raise on technical failure; retain valid negative scientific results.

Register the module path in the bench registry in `flybrain/bench/core.py`, then create a plan with its question, hypothesis, rationale, success criteria, limitations, biological basis, engineering assumptions, and claim scope. Heavy dependencies belong inside the execution path so configuration and ledger tools remain lightweight. An optional `plan(parameters)` helper can describe the work without running it.

Place outcome metrics under `effects`, `paired_effects`, or `summary` for generic numeric comparisons; keep validation and provenance separate. Use stable named dictionary entries rather than anonymous array positions for comparable metrics. Change the experiment version when metric or intervention semantics change. The bench does not impose a sensory representation, latent-state vocabulary, reward, neuron model, or inference framework. The current plugin still contains its own body/controller construction; interchangeable neural or body backends will need explicit adapters in a future experiment.

Start each new capability with a discriminating observation and a simpler comparison. A biologically motivated model must explain which measured circuit properties constrain it and which choices are ours. Active inference, reinforcement learning, fixed feedback, and connectome-constrained dynamics can be compared where appropriate. User inspiration guides the questions; it does not predetermine the winning mechanism.

The [external research ledger](external-research.md) records available components and their adoption limits. A future experiment tracker can ingest these records when shared search, plots, or larger campaigns justify it; no tracker integration is implemented yet.
