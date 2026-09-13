"""Read-only, cached presentation of saved experiments for the local viewer."""

from __future__ import annotations

from datetime import datetime, timezone
import html
import json
from pathlib import Path
import re
import threading
import time
from typing import Any

from flybrain.bench.core import DEFAULT_OUTPUT_ROOT, list_runs


RUN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,180}\Z")
MAX_DOCUMENT_BYTES = 1_000_000
REFRESH_SECONDS = 5.0


def _read_document(path: Path) -> str:
    # Limit the actual read, including a file that grows while being read.
    with path.open("rb") as handle:
        raw = handle.read(MAX_DOCUMENT_BYTES + 1)
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ValueError("Saved document is too large to display.")
    return raw.decode("utf-8")


def _read_object(path: Path) -> dict[str, Any]:
    def reject_constant(value: str) -> None:
        raise ValueError(f"Invalid non-finite value in saved record: {value}")

    value = json.loads(_read_document(path), parse_constant=reject_constant)
    if not isinstance(value, dict):
        raise ValueError("Saved record must be an object.")
    return value


def _safe_child(parent: Path, name: str) -> Path:
    child = (parent / name).resolve()
    if not child.is_relative_to(parent.resolve()):
        raise ValueError("Saved document is outside this experiment.")
    return child


def _text(value: Any, fallback: str = "") -> str:
    return value if isinstance(value, str) else fallback


class BenchOverview:
    """Keep disk scanning out of the live simulation/state polling path."""

    def __init__(self, root: Path = DEFAULT_OUTPUT_ROOT) -> None:
        self.root = root.resolve()
        self._lock = threading.Lock()
        self._cached: dict[str, Any] | None = None
        self._refreshed_at = float("-inf")

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            now = time.monotonic()
            if self._cached is None or now - self._refreshed_at >= REFRESH_SECONDS:
                try:
                    self._cached = self._collect()
                except (OSError, ValueError, TypeError) as exc:
                    self._cached = {"status": "error", "counts": {}, "runs": [], "error": str(exc)}
                self._refreshed_at = now
            # The handler and future consumers must not mutate our cache.
            return json.loads(json.dumps(self._cached, allow_nan=False))

    def _collect(self) -> dict[str, Any]:
        rows = list_runs(self.root)
        counts = {key: 0 for key in ("completed", "failed", "interrupted", "running", "unknown")}
        for row in rows:
            status = row.get("status")
            counts[status if status in counts else "unknown"] += 1
        runs = []
        for row in rows[:4]:
            directory = Path(row["run_dir"])
            if not directory.resolve().is_relative_to(self.root):
                continue
            run_id = directory.name
            record: dict[str, Any] = {
                "run_id": run_id,
                "name": _text(row.get("name"), run_id),
                "status": _text(row.get("status"), "unknown"),
                "created_utc": row.get("created_utc"),
                "trials_recorded": row.get("trials_recorded"),
                "expected_trials": None,
                "claim_scope": "",
                "question": "",
                "parameters": {},
                "validation": None,
                "report_url": None,
                "note_count": 0,
            }
            try:
                manifest = _read_object(_safe_child(directory, "manifest.json"))
                plan = manifest["resolved_plan"]
                parameters = plan["parameters"]
                research = plan["research"]
                if not isinstance(parameters, dict) or not isinstance(research, dict):
                    raise ValueError("Saved experiment metadata is malformed.")
                record["parameters"] = {
                    key: parameters[key] for key in (
                        "seeds", "duration_s", "pulse_start_s", "pulse_duration_s",
                        "pulse_weight_multiple", "pulse_direction",
                    ) if key in parameters
                }
                # Only this experiment has the fixed two-by-two + repeat design.
                seeds = parameters.get("seeds")
                if manifest.get("experiment_id") == "controller_interventions" and isinstance(seeds, list):
                    record["expected_trials"] = 4 * len(seeds) + 1
                record["question"] = _text(research.get("question"))
                record["claim_scope"] = _text(research.get("claim_scope"))
                results_path = _safe_child(directory, "results.json")
                if record["status"] == "completed" and results_path.is_file():
                    analysis = _read_object(results_path).get("analysis", {})
                    validation = analysis.get("validation", {}) if isinstance(analysis, dict) else {}
                    if isinstance(validation, dict):
                        gates = {key: value for key, value in validation.items() if isinstance(value, bool)}
                        if gates:
                            record["validation"] = {
                                "passed": sum(gates.values()), "total": len(gates),
                                "failed": [key for key, value in gates.items() if not value],
                            }
                notes_path = _safe_child(directory, "notes")
                if notes_path.is_dir():
                    record["note_count"] = sum(1 for path in notes_path.glob("*.json") if path.is_file())
                if RUN_ID_RE.fullmatch(run_id) and _safe_child(directory, "report.md").is_file():
                    record["report_url"] = f"/bench/{run_id}/report"
            except (OSError, ValueError, TypeError, KeyError) as exc:
                record["read_error"] = str(exc)
                record["validation"] = None
            runs.append(record)
        return {
            "status": "ready", "counts": counts, "runs": runs,
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        }

    def report_html(self, run_id: str) -> bytes:
        if not RUN_ID_RE.fullmatch(run_id):
            raise ValueError("Invalid saved experiment identifier.")
        directory = _safe_child(self.root, run_id)
        report = _read_document(_safe_child(directory, "report.md"))
        sections = [_render_markdown(report)]
        notes_path = _safe_child(directory, "notes")
        if notes_path.is_dir():
            note_files = sorted(notes_path.glob("*.json"))[-10:]
            if note_files:
                sections.append("<h2>Appended research notes</h2><p>Latest ten notes, in saved order.</p>")
            for note_path in note_files:
                try:
                    note = _read_object(_safe_child(notes_path, note_path.name))
                    sections.append(f"<section class=note><h3>{html.escape(note_path.stem)}</h3>")
                    for field in ("observation", "interpretation", "limitations", "next_action", "claim_scope"):
                        value = note.get(field)
                        if isinstance(value, list):
                            body = "<ul>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in value) + "</ul>"
                        else:
                            body = f"<p>{html.escape(str(value or 'Not recorded'))}</p>"
                        sections.append(f"<h4>{html.escape(field.replace('_', ' ').capitalize())}</h4>{body}")
                    sections.append("</section>")
                except (OSError, ValueError) as exc:
                    sections.append(f"<p>Note unavailable: {html.escape(str(exc))}</p>")
        title = html.escape(run_id)
        page = (
            "<!doctype html><html lang=en><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>Saved experiment · {title}</title>"
            "<link rel=stylesheet href=/bench-report.css><body><main>"
            "<nav><a href=/>Back to the live fly</a><span>Saved experiment</span></nav>"
            + "".join(sections) + "</main></body></html>"
        )
        return page.encode("utf-8")


def _render_markdown(text: str) -> str:
    """Small escaped renderer for our generated headings, bullets and JSON blocks.

    No raw HTML, remote resources or Markdown links are executed. Source reports
    remain untouched; this is a presentation of locally saved evidence.
    """
    output: list[str] = []
    code: list[str] | None = None
    for line in text.splitlines():
        if line.startswith("```"):
            if code is None:
                code = []
            else:
                output.append("<details><summary>Recorded values</summary><pre>" + html.escape("\n".join(code)) + "</pre></details>")
                code = None
            continue
        if code is not None:
            code.append(line)
            continue
        escaped = html.escape(line)
        if line.startswith("### "):
            output.append(f"<h3>{html.escape(line[4:])}</h3>")
        elif line.startswith("## "):
            output.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            output.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("- "):
            output.append(f"<p class=bullet>• {html.escape(line[2:])}</p>")
        elif line.strip():
            # Only our basic emphasis markers are interpreted, after escaping.
            escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
            escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
            output.append(f"<p>{escaped}</p>")
    if code is not None:
        output.append("<pre>" + html.escape("\n".join(code)) + "</pre>")
    return "\n".join(output)
