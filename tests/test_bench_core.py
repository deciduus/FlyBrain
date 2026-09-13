"""Data-integrity tests for the local bench without loading FlyGym or MuJoCo."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

from flybrain.bench import core
from flybrain.bench.__main__ import main as cli_main


PLUGIN_NAME = "bench_test_plugin"


class BenchCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name) / "bench-output"
        self.plan_path = Path(self.temporary.name) / "plan.json"
        self.calls = 0
        self.original_registry = dict(core._EXPERIMENTS)
        plugin = types.ModuleType(PLUGIN_NAME)
        plugin.__file__ = __file__
        plugin.EXPERIMENT_ID = "fake_probe"
        plugin.EXPERIMENT_VERSION = "test-1"

        def validate_parameters(parameters: dict) -> dict:
            if set(parameters) != {"value", "fail"}:
                raise ValueError("unexpected fake parameter")
            if not isinstance(parameters["value"], int) or not isinstance(parameters["fail"], bool):
                raise ValueError("invalid fake parameter")
            return {"value": parameters["value"], "fail": parameters["fail"]}

        def run(parameters: dict, record_trial) -> dict:
            self.calls += 1
            record_trial({"trial": 1, "metric": parameters["value"]})
            if parameters["fail"]:
                raise RuntimeError("planned partial failure")
            record_trial({"trial": 2, "metric": parameters["value"] + 1})
            return {
                "paired_effects": {"metric": parameters["value"]},
                "validation": {"invariants_passed": True},
                "wall_s": 999.0,
            }

        plugin.validate_parameters = validate_parameters
        plugin.run = run
        sys.modules[PLUGIN_NAME] = plugin
        core._EXPERIMENTS.clear()
        core.register_experiment("fake_probe", PLUGIN_NAME)

    def tearDown(self) -> None:
        core._EXPERIMENTS.clear()
        core._EXPERIMENTS.update(self.original_registry)
        sys.modules.pop(PLUGIN_NAME, None)
        self.temporary.cleanup()

    def write_plan(self, *, value: int = 1, fail: bool = False, extra: dict | None = None) -> None:
        plan = {
            "schema": core.PLAN_SCHEMA,
            "name": "fake-probe",
            "experiment": "fake_probe",
            "parameters": {"value": value, "fail": fail},
            "research": {
                "question": "Does the fake probe record durable trials?",
                "hypothesis": "A fixed input produces a fixed metric.",
                "rationale": "Exercises storage without simulator imports.",
                "success_criteria": ["records persist"],
                "limitations": ["synthetic plugin"],
                "claim_scope": "simulation_mechanism",
                "biological_basis": ["none for this storage test"],
                "engineering_assumptions": ["temporary filesystem"],
            },
        }
        if extra:
            plan.update(extra)
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")

    def manifest(self, run_dir: Path) -> dict:
        return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))

    def test_unique_attempts_and_provenance_fingerprint(self) -> None:
        self.write_plan()
        first = core.run_plan(self.plan_path, self.root)
        second = core.run_plan(self.plan_path, self.root)
        self.assertNotEqual(first, second)
        self.assertTrue((first / "trials" / "0001.json").is_file())
        self.assertTrue((second / "trials" / "0002.json").is_file())
        manifest = self.manifest(first)
        self.assertEqual(manifest["status"], "completed")
        self.assertEqual(manifest["submitted_plan"]["parameters"], {"value": 1, "fail": False})
        self.assertEqual(manifest["resolved_plan"]["parameters"], {"value": 1, "fail": False})
        self.assertEqual(manifest["plan_sha256"], core._sha256_file(self.plan_path))
        self.assertEqual((first / "submitted-plan.json").read_bytes(), self.plan_path.read_bytes())
        self.assertEqual(
            manifest["resolved_plan_sha256"], core._sha256_file(first / "resolved-plan.json")
        )
        # A source archive can run the bench without Git metadata.
        self.assertEqual(manifest["provenance"]["git_head"], core._safe_git(["rev-parse", "HEAD"]))
        self.assertIn("flybrain/bench/core.py", manifest["provenance"]["source_sha256"])
        self.assertTrue((first / "results.json").is_file())
        report = (first / "report.md").read_text(encoding="utf-8")
        self.assertIn("Pending.", report)
        self.assertIn("Experiment-supplied validation", report)
        self.assertIn("Engineering assumptions", report)

    def test_partial_failure_retains_trial_and_terminal_manifest(self) -> None:
        self.write_plan(fail=True)
        with self.assertRaises(core.BenchRunFailed) as raised:
            core.run_plan(self.plan_path, self.root)
        run_dir = raised.exception.run_dir
        manifest = self.manifest(run_dir)
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(manifest["trials_recorded"], 1)
        self.assertTrue((run_dir / "trials" / "0001.json").is_file())
        self.assertFalse((run_dir / "results.json").exists())
        report = (run_dir / "report.md").read_text(encoding="utf-8")
        self.assertIn("planned partial failure", report)

    def test_invalid_plan_rejected_before_plugin_execution(self) -> None:
        self.write_plan(extra={"unknown": "reject me"})
        with self.assertRaises(ValueError):
            core.run_plan(self.plan_path, self.root)
        self.assertEqual(self.calls, 0)
        self.assertFalse(self.root.exists())

    def test_empty_claim_scope_rejected_before_plugin_execution(self) -> None:
        self.write_plan()
        plan = json.loads(self.plan_path.read_text(encoding="utf-8"))
        plan["research"]["claim_scope"] = ""
        self.plan_path.write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaises(ValueError):
            core.run_plan(self.plan_path, self.root)
        self.assertEqual(self.calls, 0)
        self.assertFalse(self.root.exists())

    def test_compare_marks_changed_parameters_exploratory(self) -> None:
        self.write_plan(value=1)
        first = core.run_plan(self.plan_path, self.root)
        self.write_plan(value=2)
        second = core.run_plan(self.plan_path, self.root)
        comparison = core.compare_runs(first, second)
        self.assertEqual(comparison["comparison_kind"], "exploratory_not_matched_benchmark")
        self.assertIn("value", comparison["parameter_differences"])
        self.assertIn("paired_effects.metric", comparison["shared_effect_metric_changes"])
        self.assertNotIn("wall_s", comparison["shared_effect_metric_changes"])
        self.assertIn("refused", comparison["competence_ranking"])

    def test_notes_are_append_only_and_linked_to_the_run(self) -> None:
        self.write_plan()
        run_dir = core.run_plan(self.plan_path, self.root)
        note = {
            "schema": core.NOTE_SCHEMA,
            "observation": "The stored metric changed under a declared input.",
            "interpretation": "No biological interpretation is made.",
            "limitations": ["synthetic plugin"],
            "next_action": "Inspect a second declared condition.",
            "claim_scope": "simulation_mechanism",
        }
        first = core.append_note(run_dir, note)
        second = core.append_note(run_dir, note)
        self.assertNotEqual(first, second)
        self.assertEqual(json.loads(first.read_text(encoding="utf-8")), note)
        events = (run_dir / "events.jsonl").read_text(encoding="utf-8")
        self.assertIn("note_appended", events)

    def test_list_keeps_missing_and_corrupt_attempts_visible(self) -> None:
        self.write_plan()
        core.run_plan(self.plan_path, self.root)
        (self.root / "missing-manifest").mkdir()
        corrupt = self.root / "corrupt-manifest"
        corrupt.mkdir()
        (corrupt / "manifest.json").write_text("{not json", encoding="utf-8")
        structural = self.root / "structural-corrupt-manifest"
        structural.mkdir()
        (structural / "manifest.json").write_text(
            json.dumps({"schema": core.MANIFEST_SCHEMA, "status": []}), encoding="utf-8"
        )
        listed = core.list_runs(self.root)
        statuses = {item["status"] for item in listed}
        self.assertIn("completed", statuses)
        self.assertIn("unknown_missing_manifest", statuses)
        self.assertIn("corrupt_manifest", statuses)
        structural_entry = next(item for item in listed if item["run_dir"].endswith("structural-corrupt-manifest"))
        self.assertEqual(structural_entry["status"], "corrupt_manifest")

    def test_note_cli_rejects_duplicate_json_keys(self) -> None:
        self.write_plan()
        run_dir = core.run_plan(self.plan_path, self.root)
        note_file = Path(self.temporary.name) / "duplicate-note.json"
        note_file.write_text('{"schema":"a","schema":"b"}', encoding="utf-8")
        self.assertEqual(cli_main(["note", str(run_dir), "--file", str(note_file)]), 2)
        self.assertFalse((run_dir / "notes").exists())


if __name__ == "__main__":
    unittest.main()
