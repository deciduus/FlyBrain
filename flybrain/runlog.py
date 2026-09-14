"""Append-only backend activity log, for live observability.

Any run, probe, or ad-hoc experiment calls log() to leave a timestamped line in
outputs/activity.jsonl. The live dashboard (scripts/live_dashboard.py) tails it,
so backend fly work shows up as it happens, not only finished tracked runs.
Best-effort: logging never raises into the caller.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import time

_LOG = Path(__file__).resolve().parents[1] / "outputs" / "activity.jsonl"


def log(event: str, kind: str = "backend", **detail) -> None:
    try:
        _LOG.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "clock": time.strftime("%H:%M:%S"), "kind": kind, "event": event, "detail": detail}
        with open(_LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        # keep the file bounded
        if _LOG.stat().st_size > 400_000:
            lines = _LOG.read_text(encoding="utf-8").splitlines()[-400:]
            _LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass


_RESULTS = Path(__file__).resolve().parents[1] / "outputs" / "walk-learning" / "results.jsonl"


def result(title: str, clip: str = "", **metrics) -> None:
    """Record a finished experiment with an optional clip and headline metrics, for the dashboard."""
    try:
        _RESULTS.parent.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.time(), "clock": time.strftime("%H:%M:%S"), "title": title, "clip": clip, "metrics": metrics}
        with open(_RESULTS, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        if _RESULTS.stat().st_size > 200_000:
            lines = _RESULTS.read_text(encoding="utf-8").splitlines()[-100:]
            _RESULTS.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass


def results(n: int = 12) -> list[dict]:
    try:
        lines = _RESULTS.read_text(encoding="utf-8").splitlines()[-n:]
        out = []
        for ln in lines:
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
        return list(reversed(out))
    except Exception:
        return []


def tail(n: int = 24) -> list[dict]:
    try:
        lines = _LOG.read_text(encoding="utf-8").splitlines()[-n:]
        out = []
        for ln in lines:
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
        return list(reversed(out))
    except Exception:
        return []
