"""Saved experiment UI reads remain bounded, truthful, and local."""

from __future__ import annotations

from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app import FlyBrainServer, Handler
from flybrain.bench.core import MANIFEST_SCHEMA
from flybrain.bench_view import BenchOverview


class BenchViewTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.view = BenchOverview(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def attempt(self, run_id="20260913-reference-abc", status="completed"):
        path = self.root / run_id
        path.mkdir()
        manifest = {
            "schema": MANIFEST_SCHEMA,
            "status": status,
            "created_utc": "2026-09-13T01:00:00Z",
            "experiment_id": "controller_interventions",
            "experiment_version": "1",
            "trials_recorded": 13 if status == "completed" else 2,
            "resolved_plan": {
                "name": "reference",
                "parameters": {"seeds": [0, 1, 2], "duration_s": 1.5},
                "research": {"question": "Does correction change the push response?", "claim_scope": "simulation_mechanism"},
            },
        }
        (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (path / "results.json").write_text(json.dumps({"analysis": {"validation": {"repeat": True, "pulse": True, "delta": 0.0}}}), encoding="utf-8")
        (path / "report.md").write_text("# Reference\n\nStatus: **completed**\n", encoding="utf-8")
        return path

    def test_summary_keeps_execution_and_validation_separate(self):
        completed = self.attempt()
        self.attempt("20260914-running-def", "running")
        notes = completed / "notes"
        notes.mkdir()
        (notes / "one.json").write_text("{}", encoding="utf-8")
        summary = self.view.snapshot()
        self.assertEqual(summary["counts"]["completed"], 1)
        self.assertEqual(summary["counts"]["running"], 1)
        running, done = summary["runs"]
        self.assertIsNone(running["validation"])
        self.assertEqual(done["validation"], {"passed": 2, "total": 2, "failed": []})
        self.assertEqual(done["expected_trials"], 13)
        self.assertEqual(done["note_count"], 1)
        self.assertEqual(done["report_url"], "/bench/20260913-reference-abc/report")

    def test_unreadable_results_do_not_report_passed_checks(self):
        path = self.attempt()
        (path / "results.json").write_text('{"analysis": {"value": NaN}}', encoding="utf-8")
        summary = self.view.snapshot()
        self.assertEqual(summary["status"], "ready")
        self.assertEqual(summary["runs"][0]["status"], "completed")
        self.assertIsNone(summary["runs"][0]["validation"])
        self.assertIn("read_error", summary["runs"][0])

    def test_snapshot_cache_isolated_and_refreshes(self):
        self.attempt()
        first = self.view.snapshot()
        first["counts"]["completed"] = 999
        first["runs"][0]["parameters"]["seeds"].clear()
        self.attempt("20260914-next-def")
        cached = self.view.snapshot()
        self.assertEqual(cached["counts"]["completed"], 1)
        self.assertEqual(cached["runs"][0]["parameters"]["seeds"], [0, 1, 2])
        with patch("flybrain.bench_view.REFRESH_SECONDS", 0.0):
            self.assertEqual(self.view.snapshot()["counts"]["completed"], 2)

    def test_report_escapes_content_including_notes_and_rejects_paths(self):
        path = self.attempt()
        (path / "report.md").write_text('# <script>alert(1)</script>\n\n```json\n{"key":"<img onerror=bad>"}\n```\n', encoding="utf-8")
        notes = path / "notes"
        notes.mkdir()
        (notes / "one.json").write_text(json.dumps({"observation": "<svg onload=bad>", "limitations": ["<iframe>"]}), encoding="utf-8")
        page = self.view.report_html(path.name).decode("utf-8")
        self.assertNotIn("<script>", page)
        self.assertNotIn("<svg", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("Appended research notes", page)
        for run_id in ("../outside", "a/b", "a\\b", "%2e%2e", ""):
            with self.subTest(run_id=run_id), self.assertRaises(ValueError):
                self.view.report_html(run_id)

    def test_http_routes_serve_summary_and_report_with_existing_local_headers(self):
        path = self.attempt()
        server = FlyBrainServer(("127.0.0.1", 0), Handler, runtime=None)
        server.bench = self.view
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
        try:
            connection.request("GET", "/api/bench")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertEqual(json.loads(response.read())["runs"][0]["run_id"], path.name)
            connection.request("GET", f"/bench/{path.name}/report")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertIn("default-src 'self'", response.getheader("Content-Security-Policy"))
            self.assertIn(b"Saved experiment", response.read())
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
