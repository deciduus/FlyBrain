"""Storage, provenance, and command helpers for modular local experiments."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import importlib
import importlib.metadata
import json
import math
from pathlib import Path
import platform
import re
import subprocess
from typing import Any, Callable
from uuid import uuid4


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "outputs" / "bench"
PLAN_SCHEMA = "flybrain.bench.plan.v1"
MANIFEST_SCHEMA = "flybrain.bench.manifest.v1"
NOTE_SCHEMA = "flybrain.bench.note.v1"
NAME_RE = re.compile(r"^[a-z0-9]+(?:[a-z0-9-]*[a-z0-9]+)?$")
EXPERIMENT_RE = re.compile(r"^[a-z0-9]+(?:[a-z0-9_]*[a-z0-9]+)?$")

# Values are import paths, so listing attempts does not import simulator packages.
_EXPERIMENTS: dict[str, str] = {
    "controller_interventions": "flybrain.bench.experiments.controller_interventions",
}


class BenchRunFailed(RuntimeError):
    """Execution failed after an attempt directory was created."""

    def __init__(self, run_dir: Path, cause: BaseException) -> None:
        self.run_dir = run_dir
        self.cause = cause
        super().__init__(f"Bench run failed in {run_dir}: {type(cause).__name__}: {cause}")


def register_experiment(experiment_id: str, module_path: str) -> None:
    """Register an experiment module path without importing it."""
    if not isinstance(experiment_id, str) or not EXPERIMENT_RE.fullmatch(experiment_id):
        raise ValueError("Experiment IDs must be lowercase identifiers.")
    if not isinstance(module_path, str) or not module_path:
        raise ValueError("Experiment module paths must be nonempty strings.")
    _EXPERIMENTS[experiment_id] = module_path


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _attempt_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _strict_json(value: Any, path: str = "$") -> Any:
    """Return JSON-only data, rejecting NaN, tuples, and non-string keys."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must be finite JSON.")
        return value
    if isinstance(value, list):
        return [_strict_json(item, f"{path}[{index}]") for index, item in enumerate(value)]
    if isinstance(value, dict):
        output: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} has a non-string key.")
            output[key] = _strict_json(item, f"{path}.{key}")
        return output
    raise ValueError(f"{path} is not strict JSON ({type(value).__name__}).")


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant {value!r} is not allowed.")


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r} is not allowed.")
        result[key] = value
    return result


def _read_json(path: Path) -> Any:
    try:
        data = path.read_bytes()
        return json.loads(
            data.decode("utf-8"),
            parse_constant=_reject_constant,
            object_pairs_hook=_reject_duplicates,
        )
    except OSError as exc:
        raise ValueError(f"Cannot read JSON file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(_strict_json(value), indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_json(path: Path, value: Any) -> None:
    _write_bytes(path, _json_bytes(value))


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def _append_event(run_dir: Path, event: str, **details: Any) -> None:
    payload = _strict_json({"at_utc": _utc_now(), "event": event, **details})
    with (run_dir / "events.jsonl").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _safe_git(args: list[str]) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-c", f"safe.directory={PROJECT_ROOT.as_posix()}", *args],
            cwd=PROJECT_ROOT, capture_output=True, text=True, check=False,
        )
    except OSError:
        return None
    return completed.stdout.strip() if completed.returncode == 0 else None


def _source_hashes(plugin: Any) -> dict[str, str]:
    files = sorted((PROJECT_ROOT / "flybrain").rglob("*.py"))
    plugin_file = getattr(plugin, "__file__", None)
    if plugin_file:
        files.append(Path(plugin_file).resolve())
    hashes: dict[str, str] = {}
    for source in files:
        resolved = source.resolve()
        if not resolved.is_file():
            continue
        try:
            label = str(resolved.relative_to(PROJECT_ROOT)).replace("\\", "/")
        except ValueError:
            label = str(resolved)
        hashes[label] = _sha256_file(resolved)
    return hashes


def _package_versions() -> dict[str, str | None]:
    names = ("flygym", "mujoco", "numpy", "numba", "Pillow")
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _provenance(plugin: Any) -> dict[str, Any]:
    status = _safe_git(["status", "--porcelain"])
    return {
        "git_head": _safe_git(["rev-parse", "HEAD"]),
        "git_dirty": bool(status) if status is not None else None,
        "source_sha256": _source_hashes(plugin),
        "package_versions": _package_versions(),
        "platform": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
        },
    }


def _load_experiment(experiment_id: str) -> Any:
    module_path = _EXPERIMENTS.get(experiment_id)
    if module_path is None:
        choices = ", ".join(sorted(_EXPERIMENTS)) or "none"
        raise ValueError(f"Unknown experiment {experiment_id!r}; registered: {choices}.")
    module = importlib.import_module(module_path)
    if getattr(module, "EXPERIMENT_ID", None) != experiment_id:
        raise ValueError(f"Experiment module {module_path} does not declare {experiment_id!r}.")
    if not isinstance(getattr(module, "EXPERIMENT_VERSION", None), str):
        raise ValueError(f"Experiment module {module_path} has no string EXPERIMENT_VERSION.")
    if not callable(getattr(module, "validate_parameters", None)) or not callable(getattr(module, "run", None)):
        raise ValueError(f"Experiment module {module_path} must provide validate_parameters and run.")
    return module


def _validate_research(research: Any) -> dict[str, Any]:
    if not isinstance(research, dict):
        raise ValueError("research must be an object.")
    expected = {
        "question", "hypothesis", "rationale", "success_criteria", "limitations",
        "claim_scope", "biological_basis", "engineering_assumptions",
    }
    if set(research) != expected:
        raise ValueError(f"research keys must be exactly {sorted(expected)}.")
    for key in ("question", "hypothesis", "rationale"):
        if not isinstance(research[key], str) or not research[key].strip():
            raise ValueError(f"research.{key} must be a nonempty string.")
    for key in ("success_criteria", "limitations", "biological_basis", "engineering_assumptions"):
        if not isinstance(research[key], list) or not all(isinstance(item, str) and item.strip() for item in research[key]):
            raise ValueError(f"research.{key} must be a list of nonempty strings.")
    if not isinstance(research["claim_scope"], str) or not research["claim_scope"].strip():
        raise ValueError("research.claim_scope must be a nonempty string.")
    return _strict_json(research, "research")


def validate_plan(plan_path: str | Path) -> dict[str, Any]:
    """Read, strictly validate, and resolve a plan before any attempt is created."""
    path = Path(plan_path).resolve()
    try:
        submitted_bytes = path.read_bytes()
        parsed = json.loads(
            submitted_bytes.decode("utf-8"), parse_constant=_reject_constant,
            object_pairs_hook=_reject_duplicates,
        )
    except OSError as exc:
        raise ValueError(f"Cannot read JSON file {path}: {exc}") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
    raw = _strict_json(parsed, "plan")
    if not isinstance(raw, dict):
        raise ValueError("Plan must be a JSON object.")
    expected = {"schema", "name", "experiment", "parameters", "research"}
    if set(raw) != expected:
        raise ValueError(f"Plan keys must be exactly {sorted(expected)}.")
    if raw["schema"] != PLAN_SCHEMA:
        raise ValueError(f"Plan schema must be {PLAN_SCHEMA!r}.")
    if not isinstance(raw["name"], str) or not NAME_RE.fullmatch(raw["name"]):
        raise ValueError("Plan name must be a lowercase slug.")
    if not isinstance(raw["experiment"], str):
        raise ValueError("Plan experiment must be a string.")
    if not isinstance(raw["parameters"], dict):
        raise ValueError("Plan parameters must be an object.")
    research = _validate_research(raw["research"])
    plugin = _load_experiment(raw["experiment"])
    resolved_parameters = _strict_json(plugin.validate_parameters(raw["parameters"]), "resolved_parameters")
    if not isinstance(resolved_parameters, dict):
        raise ValueError("Experiment validate_parameters must return an object.")
    return {
        "submitted": raw,
        "resolved": {
            **raw,
            "parameters": resolved_parameters,
            "research": research,
            "experiment_version": plugin.EXPERIMENT_VERSION,
        },
        "plugin": plugin,
        "plan_path": path,
        "submitted_bytes": submitted_bytes,
        "plan_sha256": _sha256_bytes(submitted_bytes),
    }


def _new_run_dir(output_root: str | Path | None, name: str) -> Path:
    root = Path(output_root).resolve() if output_root is not None else DEFAULT_OUTPUT_ROOT
    root.mkdir(parents=True, exist_ok=True)
    while True:
        candidate = root / f"{_attempt_stamp()}-{name}-{uuid4().hex[:10]}"
        try:
            candidate.mkdir()
            return candidate
        except FileExistsError:
            continue


def _error_details(exc: BaseException) -> dict[str, str]:
    return {"type": type(exc).__name__, "message": str(exc)}


def _effects_summary(analysis: dict[str, Any]) -> Any:
    for key in ("effects", "paired_effects", "summary"):
        if key in analysis:
            return analysis[key]
    return {"analysis_keys": sorted(analysis)}


def _write_report(run_dir: Path, manifest: dict[str, Any], analysis: dict[str, Any] | None = None) -> None:
    research = manifest["resolved_plan"]["research"]
    lines = [
        f"# Bench attempt: {manifest['resolved_plan']['name']}",
        "",
        f"Status: **{manifest['status']}**",
        "",
        "## Question",
        "",
        research["question"],
        "",
        "## Research context",
        "",
        f"**Hypothesis:** {research['hypothesis']}",
        "",
        f"**Rationale:** {research['rationale']}",
        "",
        f"**Claim scope:** `{research['claim_scope']}`",
        "",
        "**Biological basis:**",
        "",
        *[f"- {item}" for item in research["biological_basis"]],
        "",
        "**Engineering assumptions:**",
        "",
        *[f"- {item}" for item in research["engineering_assumptions"]],
        "",
        "**Success criteria:**",
        "",
        *[f"- {item}" for item in research["success_criteria"]],
        "",
        "**Limitations:**",
        "",
        *[f"- {item}" for item in research["limitations"]],
        "",
        "## Configuration",
        "",
        "```json",
        json.dumps(manifest["resolved_plan"]["parameters"], indent=2, sort_keys=True),
        "```",
        "",
        "## Checks",
        "",
        f"- Recorded trials: {manifest['trials_recorded']}",
        f"- Plan SHA-256: `{manifest['plan_sha256']}`",
        f"- Experiment version: `{manifest['experiment_version']}`",
    ]
    if manifest.get("error"):
        lines.extend(["", "## Execution error", "", f"`{manifest['error']['type']}: {manifest['error']['message']}`"])
    if analysis is not None:
        lines.extend([
            "", "## Experiment-supplied effects summary", "", "```json",
            json.dumps(_effects_summary(analysis), indent=2, sort_keys=True), "```",
        ])
        if "validation" in analysis:
            lines.extend([
                "", "## Experiment-supplied validation", "", "```json",
                json.dumps(analysis["validation"], indent=2, sort_keys=True), "```",
            ])
    lines.extend([
        "", "## Interpretation", "",
        "Pending. This ledger preserves supplied measurements and does not automatically draw a biological, competence, or human-reasoning conclusion.",
        "",
    ])
    (run_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")


def _write_manifest(run_dir: Path, manifest: dict[str, Any]) -> None:
    _write_json(run_dir / "manifest.json", manifest)


def run_plan(plan_path: str | Path, output_root: str | Path | None = None) -> Path:
    """Run one validated plan and return its immutable attempt directory."""
    validated = validate_plan(plan_path)
    submitted = validated["submitted"]
    resolved = validated["resolved"]
    plugin = validated["plugin"]
    run_dir = _new_run_dir(output_root, resolved["name"])
    manifest: dict[str, Any] = {
        "schema": MANIFEST_SCHEMA,
        "run_id": run_dir.name,
        "status": "running",
        "created_utc": _utc_now(),
        "started_utc": _utc_now(),
        "finished_utc": None,
        "plan_sha256": validated["plan_sha256"],
        "submitted_plan_source_sha256": validated["plan_sha256"],
        "resolved_plan_sha256": _sha256_bytes(_json_bytes(resolved)),
        "experiment_id": resolved["experiment"],
        "experiment_version": resolved["experiment_version"],
        "submitted_plan": submitted,
        "resolved_plan": resolved,
        "trials_recorded": 0,
        "provenance": _provenance(plugin),
    }
    _write_bytes(run_dir / "submitted-plan.json", validated["submitted_bytes"])
    _write_json(run_dir / "resolved-plan.json", resolved)
    _write_manifest(run_dir, manifest)
    _append_event(run_dir, "run_started", experiment=resolved["experiment"], version=resolved["experiment_version"])

    def record_trial(trial: dict[str, Any]) -> None:
        if not isinstance(trial, dict):
            raise ValueError("Trial records must be JSON objects.")
        record = _strict_json(trial, "trial")
        number = manifest["trials_recorded"] + 1
        _write_json(run_dir / "trials" / f"{number:04d}.json", record)
        manifest["trials_recorded"] = number
        _write_manifest(run_dir, manifest)
        _append_event(run_dir, "trial_recorded", number=number)

    try:
        analysis = _strict_json(plugin.run(resolved["parameters"], record_trial), "analysis")
        if not isinstance(analysis, dict):
            raise ValueError("Experiment run must return a JSON object analysis.")
        _write_json(run_dir / "results.json", {"analysis": analysis})
        manifest["status"] = "completed"
        manifest["finished_utc"] = _utc_now()
        _write_manifest(run_dir, manifest)
        _append_event(run_dir, "run_completed", trials_recorded=manifest["trials_recorded"])
        _write_report(run_dir, manifest, analysis)
        return run_dir
    except KeyboardInterrupt as exc:
        manifest["status"] = "interrupted"
        manifest["error"] = _error_details(exc)
        manifest["finished_utc"] = _utc_now()
        _write_manifest(run_dir, manifest)
        _append_event(run_dir, "run_interrupted", error=manifest["error"])
        _write_report(run_dir, manifest)
        raise BenchRunFailed(run_dir, exc) from exc
    except BaseException as exc:
        manifest["status"] = "failed"
        manifest["error"] = _error_details(exc)
        manifest["finished_utc"] = _utc_now()
        _write_manifest(run_dir, manifest)
        _append_event(run_dir, "run_failed", error=manifest["error"])
        _write_report(run_dir, manifest)
        raise BenchRunFailed(run_dir, exc) from exc


def _manifest_at(run_dir: str | Path) -> tuple[Path, dict[str, Any]]:
    path = Path(run_dir).resolve()
    manifest_path = path / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"No manifest.json in {path}.")
    manifest = _strict_json(_read_json(manifest_path), "manifest")
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError(f"Invalid bench manifest in {path}.")
    return path, manifest


def list_runs(output_root: str | Path | None = None) -> list[dict[str, Any]]:
    """List every manifest, including incomplete and failed attempts."""
    root = Path(output_root).resolve() if output_root is not None else DEFAULT_OUTPUT_ROOT
    if not root.exists():
        return []
    runs = []
    for run_dir in sorted((item for item in root.iterdir() if item.is_dir()), reverse=True):
        manifest_path = run_dir / "manifest.json"
        if not manifest_path.is_file():
            runs.append({"run_dir": str(run_dir.resolve()), "status": "unknown_missing_manifest"})
            continue
        try:
            run_dir, manifest = _manifest_at(run_dir)
            resolved_plan = manifest["resolved_plan"]
            required_strings = ("status", "created_utc", "experiment_id", "experiment_version")
            if not isinstance(resolved_plan, dict) or not all(
                isinstance(manifest[key], str) for key in required_strings
            ) or not isinstance(resolved_plan["name"], str) or isinstance(manifest["trials_recorded"], bool) or not isinstance(manifest["trials_recorded"], int):
                raise ValueError("Manifest has invalid listing fields.")
            entry = {
                "run_dir": str(run_dir), "status": manifest["status"],
                "created_utc": manifest["created_utc"], "experiment_id": manifest["experiment_id"],
                "experiment_version": manifest["experiment_version"], "name": resolved_plan["name"],
                "trials_recorded": manifest["trials_recorded"],
            }
        except (KeyError, TypeError, ValueError) as exc:
            runs.append({"run_dir": str(run_dir.resolve()), "status": "corrupt_manifest", "error": str(exc)})
            continue
        runs.append(entry)
    return runs


def _flatten_numbers(value: Any, prefix: str = "") -> dict[str, float]:
    output: dict[str, float] = {}
    if isinstance(value, bool):
        return output
    if isinstance(value, (int, float)) and math.isfinite(float(value)):
        output[prefix or "$"] = float(value)
    elif isinstance(value, dict):
        for key, item in value.items():
            output.update(_flatten_numbers(item, f"{prefix}.{key}" if prefix else key))
    return output


def _designated_effects(analysis: Any) -> dict[str, Any]:
    if not isinstance(analysis, dict):
        return {}
    return {key: analysis[key] for key in ("effects", "paired_effects", "summary") if key in analysis}


def _parameter_differences(first: dict[str, Any], second: dict[str, Any]) -> dict[str, dict[str, Any]]:
    keys = sorted(set(first) | set(second))
    return {key: {"a": first.get(key), "b": second.get(key)} for key in keys if first.get(key) != second.get(key)}


def compare_runs(run_dir_a: str | Path, run_dir_b: str | Path) -> dict[str, Any]:
    """Compare provenance and supplied numeric analysis without declaring a winner."""
    path_a, a = _manifest_at(run_dir_a)
    path_b, b = _manifest_at(run_dir_b)
    same_experiment = (a["experiment_id"], a["experiment_version"]) == (b["experiment_id"], b["experiment_version"])
    parameter_differences = _parameter_differences(a["resolved_plan"]["parameters"], b["resolved_plan"]["parameters"])
    sources_a = a["provenance"]["source_sha256"]
    sources_b = b["provenance"]["source_sha256"]
    source_changes = _parameter_differences(sources_a, sources_b)
    completed = a["status"] == b["status"] == "completed"
    result: dict[str, Any] = {
        "run_a": str(path_a), "run_b": str(path_b),
        "status_a": a["status"], "status_b": b["status"],
        "same_experiment_and_version": same_experiment,
        "parameter_differences": parameter_differences,
        "source_changes": source_changes,
        "competence_ranking": "refused: no automatic winner or competence ranking",
    }
    if not completed:
        result["comparison_kind"] = "unavailable_incomplete_or_failed"
        result["reason"] = "Both runs must be completed before analysis metrics are compared."
        return result
    if not same_experiment:
        result["comparison_kind"] = "exploratory_different_experiment"
        result["reason"] = "Experiments or versions differ; no matched benchmark is claimed."
        return result
    if parameter_differences:
        result["comparison_kind"] = "exploratory_not_matched_benchmark"
        result["reason"] = "Parameters differ; numeric changes are descriptive, not a matched benchmark."
    else:
        result["comparison_kind"] = "matched_configuration_analysis"
        result["reason"] = "Matching parameters permit descriptive analysis comparison, not an automatic conclusion."
    try:
        analysis_a = _read_json(path_a / "results.json")["analysis"]
        analysis_b = _read_json(path_b / "results.json")["analysis"]
    except (KeyError, ValueError):
        result["comparison_kind"] = "unavailable_missing_metrics"
        result["reason"] = "A completed run has no readable analysis metrics."
        return result
    effects_a = _designated_effects(analysis_a)
    effects_b = _designated_effects(analysis_b)
    numbers_a = _flatten_numbers(effects_a)
    numbers_b = _flatten_numbers(effects_b)
    shared = sorted(set(numbers_a) & set(numbers_b))
    if not shared:
        result["comparison_kind"] = "unavailable_missing_metrics"
        result["reason"] = "No shared finite numeric analysis metrics are available."
        return result
    result["effect_metric_scope"] = "Only experiment-designated effects, paired_effects, and summary fields are compared."
    result["shared_effect_metric_changes"] = {
        key: {
            "label": f"Experiment-supplied {key}", "a": numbers_a[key], "b": numbers_b[key],
            "b_minus_a": numbers_b[key] - numbers_a[key],
        }
        for key in shared
    }
    return result


def append_note(run_dir: str | Path, note: dict[str, Any]) -> Path:
    """Append a researcher-authored observation note without modifying results."""
    path, _manifest = _manifest_at(run_dir)
    strict_note = _strict_json(note, "note")
    expected = {"schema", "observation", "interpretation", "limitations", "next_action", "claim_scope"}
    if not isinstance(strict_note, dict) or set(strict_note) != expected:
        raise ValueError(f"Note keys must be exactly {sorted(expected)}.")
    if strict_note["schema"] != NOTE_SCHEMA:
        raise ValueError(f"Note schema must be {NOTE_SCHEMA!r}.")
    if not isinstance(strict_note["claim_scope"], str) or not strict_note["claim_scope"].strip():
        raise ValueError("note.claim_scope must be a nonempty string.")
    for key in ("observation", "interpretation", "next_action"):
        if not isinstance(strict_note[key], str) or not strict_note[key].strip():
            raise ValueError(f"note.{key} must be a nonempty string.")
    if not isinstance(strict_note["limitations"], list) or not all(isinstance(item, str) and item.strip() for item in strict_note["limitations"]):
        raise ValueError("note.limitations must be a list of nonempty strings.")
    note_path = path / "notes" / f"{_attempt_stamp()}-{uuid4().hex[:10]}.json"
    _write_json(note_path, strict_note)
    _append_event(path, "note_appended", note_file=str(note_path.relative_to(path)))
    return note_path
