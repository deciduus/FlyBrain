"""Brain-runtime tests for the whole-organism checkpoint (damped full graph, no body)."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
PROBE_PATH = ROOT / "scripts" / "probe_organism_persistence.py"


def _load_probe():
    spec = importlib.util.spec_from_file_location("probe_organism_persistence", PROBE_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


probe = _load_probe()
KERNEL = probe.default_kernel()
RUNTIME_PRESENT = probe.GRAPH.is_file() and probe.PINNED_DLL.is_file()
KERNEL_BOUND = KERNEL.is_file() and RUNTIME_PRESENT and probe.kernel_matches_source(KERNEL)


def _kernel_free() -> bool:
    """The damped module caches one kernel per process; a foreign one cannot be swapped."""

    loaded = probe.loaded_kernel_path()
    return loaded is None or loaded == KERNEL


@unittest.skipUnless(RUNTIME_PRESENT, "brain runtime (graph and pinned kernel) required")
@unittest.skipUnless(KERNEL_BOUND, f"damped kernel binary is not bound to flybrain/native/kernel_damped.cpp: {KERNEL}")
class OrganismCheckpointToyTests(unittest.TestCase):
    """Small-graph checks of atomicity, hash binding, strict sections and non-mutation."""

    @classmethod
    def setUpClass(cls):
        if not _kernel_free():
            raise unittest.SkipTest("another damped kernel binary is already loaded in this process")
        probe.ensure_kernel(KERNEL)
        cls.native = probe.load_native_brain_class()

    def _toy(self, directory: Path):
        from flybrain.damped import Damping
        from flybrain.neural_runtime import FixedReadoutDecoder

        brain = self.native(str(probe.toy_graph(directory)))
        damping = Damping(brain)
        decoder = FixedReadoutDecoder([{"index": 1, "type": "DNp20", "side": "R"}, {"index": 2, "type": "DNp20", "side": "L"}])
        return {"brain": brain, "damping": damping, "decoder": decoder}

    @staticmethod
    def _step(organism, current, steps):
        counts_list = []
        for _ in range(steps):
            counts, _ = organism["damping"].step_with_current(current, 0.1)
            organism["decoder"].decode(counts, 0.0001)
            counts_list.append(counts)
        return counts_list

    @staticmethod
    def _digests(organism):
        brain = organism["brain"]
        result = {name: probe.digest(getattr(brain, name)) for name in probe.NEURAL_STATE_ARRAYS}
        result.update(cursor=brain.cursor, sim_ms=brain.sim_ms, total_spikes=brain.total_spikes)
        for name in probe.DAMPING_ARRAYS:
            result[f"damping.{name}"] = probe.digest(getattr(organism["damping"], name))
        result["decoder.rates"] = probe.digest(organism["decoder"].rates)
        return result

    def test_split_run_with_pending_delay_matches_and_sections_are_strict(self):
        from flybrain.organism_checkpoint import load_organism_checkpoint, read_manifest, save_organism_checkpoint

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-") as raw:
            directory = Path(raw)
            left = self._toy(directory)
            current = np.zeros(6, dtype=np.float32)
            current[0] = 30.0
            # One hundred thirty 0.1 ms ticks: the first source spike was
            # delivered at tick 71 (resource depressed to 0.77) and the second
            # spike, fired at tick 129, is still pending in the ring buffer.
            self._step(left, current, 130)
            self.assertGreater(int(np.count_nonzero(left["brain"].queue_count)), 0)
            self.assertTrue(np.any(left["damping"].resource_time > 0))
            at_save = self._digests(left)
            path = save_organism_checkpoint(directory / "organism.npz", brain=left["brain"], damping=left["damping"],
                                            decoder=left["decoder"], world={"arena": "none"}, kernel_binary=KERNEL)
            manifest = read_manifest(path)
            self.assertEqual(manifest["present_sections"], ["damping", "decoder", "neural", "world"])
            self.assertEqual(manifest["clock"]["neural_cursor"], 130)

            right = self._toy(directory)
            with self.assertRaisesRegex(ValueError, "both be present or both absent"):
                load_organism_checkpoint(path, brain=right["brain"], decoder=right["decoder"], world={"arena": "none"},
                                         kernel_binary=KERNEL)
            with self.assertRaisesRegex(ValueError, "world description differs"):
                load_organism_checkpoint(path, brain=right["brain"], damping=right["damping"], decoder=right["decoder"],
                                         world={"arena": "other"}, kernel_binary=KERNEL)
            self.assertEqual(right["brain"].cursor, 0)
            self.assertTrue(np.all(right["damping"].resource == 1.0))
            result = load_organism_checkpoint(path, brain=right["brain"], damping=right["damping"], decoder=right["decoder"],
                                              world={"arena": "none"}, kernel_binary=KERNEL)
            self.assertEqual(result.restored_sections, ("neural", "damping", "decoder", "world"))
            self.assertIsNone(result.plasticity)
            self.assertEqual(self._digests(right), at_save)

            for _ in range(60):
                left_counts = self._step(left, current, 1)[0]
                right_counts = self._step(right, current, 1)[0]
                np.testing.assert_array_equal(left_counts, right_counts)
                self.assertEqual(self._digests(left), self._digests(right))

    def test_rejections_leave_destination_untouched(self):
        from flybrain.damped import Damping
        from flybrain.organism_checkpoint import load_organism_checkpoint, save_organism_checkpoint

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-") as raw:
            directory = Path(raw)
            source = self._toy(directory)
            current = np.zeros(6, dtype=np.float32)
            current[0] = 30.0
            self._step(source, current, 20)
            path = save_organism_checkpoint(directory / "organism.npz", brain=source["brain"], damping=source["damping"],
                                            kernel_binary=KERNEL)
            with self.assertRaises(FileExistsError):
                save_organism_checkpoint(path, brain=source["brain"], damping=source["damping"], kernel_binary=KERNEL)
            self.assertEqual(sorted(p.name for p in directory.iterdir()), ["organism.npz", "toy.npz"])

            target = self._toy(directory)
            self._step(target, current, 3)
            before = self._digests(target)

            other_parameters = Damping(target["brain"], depress_factor=0.5)
            with self.assertRaisesRegex(ValueError, "damping parameters differ"):
                load_organism_checkpoint(path, brain=target["brain"], damping=other_parameters, kernel_binary=KERNEL)

            with np.load(path, allow_pickle=False) as saved:
                payload = {name: saved[name] for name in saved.files}
            corrupted = payload.copy()
            corrupted["damping.resource"] = corrupted["damping.resource"].copy()
            corrupted["damping.resource"][0] = 0.5
            np.savez(directory / "corrupted.npz", **corrupted)
            with self.assertRaisesRegex(ValueError, "checksum mismatch"):
                load_organism_checkpoint(directory / "corrupted.npz", brain=target["brain"], damping=target["damping"],
                                         kernel_binary=KERNEL)

            truncated = {name: value for name, value in payload.items() if name != "damping.adapt"}
            np.savez(directory / "truncated.npz", **truncated)
            with self.assertRaisesRegex(ValueError, "unexpected or missing arrays"):
                load_organism_checkpoint(directory / "truncated.npz", brain=target["brain"], damping=target["damping"],
                                         kernel_binary=KERNEL)

            edited = payload.copy()
            manifest = json.loads(str(edited["metadata"].item()))
            manifest["sections"]["damping"]["parameters"]["depress_factor"] = 0.5
            edited["metadata"] = np.asarray(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
            np.savez(directory / "edited.npz", **edited)
            with self.assertRaisesRegex(ValueError, "binding digest mismatch"):
                load_organism_checkpoint(directory / "edited.npz", brain=target["brain"], damping=target["damping"],
                                         kernel_binary=KERNEL)

            self.assertEqual(self._digests(target), before)
            self.assertEqual(target["brain"].cursor, 3)

    def test_invalid_damping_state_is_rejected_before_publication(self):
        from flybrain.organism_checkpoint import save_organism_checkpoint

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-") as raw:
            directory = Path(raw)
            organism = self._toy(directory)
            organism["damping"].resource[0] = 0.0
            destination = directory / "invalid.npz"
            with self.assertRaisesRegex(ValueError, "resource must lie"):
                save_organism_checkpoint(destination, brain=organism["brain"], damping=organism["damping"], kernel_binary=KERNEL)
            self.assertFalse(destination.exists())
            self.assertEqual(sorted(p.name for p in directory.iterdir()), ["toy.npz"])


@unittest.skipUnless(RUNTIME_PRESENT, "brain runtime (graph and pinned kernel) required")
@unittest.skipUnless(KERNEL_BOUND, f"damped kernel binary is not bound to flybrain/native/kernel_damped.cpp: {KERNEL}")
class OrganismCheckpointFullGraphTests(unittest.TestCase):
    """Full retained graph, damped, synthetic constant current, plasticity and decoder: 100 ms + 100 ms."""

    @classmethod
    def setUpClass(cls):
        if not _kernel_free():
            raise unittest.SkipTest("another damped kernel binary is already loaded in this process")

    def test_in_process_and_fresh_process_continuation_match_exactly(self):
        from flybrain.organism_checkpoint import load_organism_checkpoint, save_organism_checkpoint

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-full-") as raw:
            directory = Path(raw)
            uninterrupted = probe.make_organism(probe.GRAPH, KERNEL)
            current = probe.stimulus(uninterrupted)
            for _ in range(probe.PREFIX_STEPS):
                probe.step_organism(uninterrupted, current)
            self.assertGreater(int(np.count_nonzero(uninterrupted["brain"].queue_count)), 0)
            self.assertTrue(np.any(uninterrupted["damping"].resource < 1.0))
            self.assertGreater(uninterrupted["plasticity"].teacher_spikes_observed, 0)
            self.assertTrue(np.any(uninterrupted["plasticity"].current_weights != uninterrupted["plasticity"].base_weights))
            self.assertTrue(np.any(uninterrupted["decoder"].rates > 0.0))
            at_save = probe.organism_digests(uninterrupted)

            checkpoint = directory / "organism.npz"
            save_organism_checkpoint(checkpoint, brain=uninterrupted["brain"], damping=uninterrupted["damping"],
                                     plasticity=uninterrupted["plasticity"], decoder=uninterrupted["decoder"],
                                     kernel_binary=KERNEL)
            reference = {"state_at_save": at_save,
                         "suffix": probe.run_suffix(uninterrupted, current, probe.SUFFIX_STEPS),
                         "final_state": probe.organism_digests(uninterrupted)}
            reference_path = directory / "reference.json"
            reference_path.write_text(json.dumps(reference), encoding="utf-8")

            # In-process restore into a fresh brain with base weights.
            restored = probe.make_organism(probe.GRAPH, KERNEL)
            result = load_organism_checkpoint(checkpoint, brain=restored["brain"], damping=restored["damping"],
                                              decoder=restored["decoder"], kernel_binary=KERNEL)
            restored["plasticity"] = result.plasticity
            self.assertEqual(result.restored_sections, ("plasticity", "neural", "damping", "decoder"))
            self.assertEqual(probe.organism_digests(restored), at_save)
            for expected in reference["suffix"]:
                counts = probe.step_organism(restored, current)
                self.assertEqual(probe.digest(counts), expected["counts_sha256"])
                self.assertEqual(int(counts.sum()), expected["counts_total"])
            self.assertEqual(probe.organism_digests(restored), reference["final_state"])

            # Fresh process restore through the probe's resume child.
            record = directory / "resume.json"
            completed = subprocess.run(
                [sys.executable, str(PROBE_PATH), "--child", "resume", "--graph", str(probe.GRAPH),
                 "--damped-kernel", str(KERNEL), "--checkpoint", str(checkpoint), "--record", str(record),
                 "--reference", str(reference_path)],
                env=probe.child_environment(KERNEL), capture_output=True, text=True, check=False, cwd=str(ROOT))
            self.assertEqual(completed.returncode, 0, completed.stderr[-4000:])
            payload = json.loads(record.read_text(encoding="utf-8"))
            self.assertNotEqual(payload["pid"], os.getpid())
            self.assertTrue(payload["exact_suffix_match"])
            self.assertEqual(payload["suffix"], reference["suffix"])
            self.assertEqual(payload["final_state"], reference["final_state"])


if __name__ == "__main__":
    unittest.main()
