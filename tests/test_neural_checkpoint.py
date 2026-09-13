from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / ".runtime" / "brain" / "source"
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))
os.environ["DOOM_KERNEL_PATH"] = str((SOURCE_ROOT / "outputs" / "doom" / "libneural.dll").resolve())

from doom.native import NativeBrain
from flybrain.neural_checkpoint import load_checkpoint, save_checkpoint


def toy_graph(directory: Path) -> Path:
    path = directory / "toy.npz"
    # A driven source with a delayed positive and negative target, plus mapped
    # retina/lamina/sugar cells.  The pending queue is observable at a short
    # checkpoint boundary.
    np.savez(
        path,
        ptr=np.array([0, 2, 2, 2, 2, 2, 2], dtype=np.int64),
        post=np.array([1, 2], dtype=np.int32),
        weight=np.array([20.0, -20.0], dtype=np.float32),
        ids=np.arange(6, dtype=np.int64),
        retina=np.empty(0, dtype=np.int32),
        uv=np.empty((0, 2), dtype=np.float32),
        lamina=np.array([0], dtype=np.int32),
        sugar=np.empty(0, dtype=np.int32),
        superclass=np.array(["test"] * 6),
    )
    return path


STATE_ARRAYS = (
    "v", "g", "refractory", "drive", "previous_drive", "queue",
    "queue_count", "counts", "luminance", "active", "active_flag",
    "nactive", "last",
)


def snapshot(brain: NativeBrain) -> dict[str, object]:
    result = {name: getattr(brain, name).copy() for name in STATE_ARRAYS}
    result.update(cursor=brain.cursor, sim_ms=brain.sim_ms, total_spikes=brain.total_spikes)
    return result


def assert_same_state(test: unittest.TestCase, left: NativeBrain, right: NativeBrain) -> None:
    for name in STATE_ARRAYS:
        np.testing.assert_array_equal(getattr(left, name), getattr(right, name), err_msg=name)
    test.assertEqual(left.cursor, right.cursor)
    test.assertEqual(left.sim_ms, right.sim_ms)
    test.assertEqual(left.total_spikes, right.total_spikes)


class NeuralCheckpointTests(unittest.TestCase):
    def test_native_split_run_matches_uninterrupted_with_pending_delay(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-checkpoint-") as raw:
            directory = Path(raw)
            graph = toy_graph(directory)
            # Fifty-four 0.1 ms ticks reaches the first source spike while its
            # 1.8 ms delivery remains pending in the ring buffer.
            prefix = [(30.0, False)] * 54
            suffix = [(0.0, False), (30.0, False), (0.0, False), (0.0, True), (0.0, False)]

            uninterrupted = NativeBrain(graph)
            for lamina, sugar in prefix:
                uninterrupted.step(np.empty(0), 0.1, sugar=sugar, lamina_bias=lamina)
            self.assertGreater(int(np.count_nonzero(uninterrupted.queue_count)), 0)

            checkpoint = directory / "state.npz"
            save_checkpoint(uninterrupted, checkpoint)
            restored = NativeBrain(graph)
            load_checkpoint(restored, checkpoint)
            assert_same_state(self, uninterrupted, restored)

            for lamina, sugar in suffix:
                left_counts, _ = uninterrupted.step(np.empty(0), 0.1, sugar=sugar, lamina_bias=lamina)
                right_counts, _ = restored.step(np.empty(0), 0.1, sugar=sugar, lamina_bias=lamina)
                np.testing.assert_array_equal(left_counts, right_counts)
                assert_same_state(self, uninterrupted, restored)

    def test_existing_destination_and_provenance_failure_do_not_mutate_target(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-checkpoint-") as raw:
            directory = Path(raw)
            graph = toy_graph(directory)
            source = NativeBrain(graph)
            source.step(np.empty(0), 0.1, lamina_bias=30.0)
            checkpoint = directory / "state.npz"
            save_checkpoint(source, checkpoint)
            with self.assertRaises(FileExistsError):
                save_checkpoint(source, checkpoint)

            target = NativeBrain(graph)
            target.step(np.empty(0), 0.1, lamina_bias=0.0)
            before = snapshot(target)
            changed_graph = directory / "changed.npz"
            with np.load(graph, allow_pickle=False) as saved:
                changed = {name: saved[name] for name in saved.files}
            changed["weight"] = changed["weight"].copy()
            changed["weight"][0] += 1.0
            np.savez(changed_graph, **changed)
            incompatible = NativeBrain(changed_graph)
            incompatible_before = snapshot(incompatible)
            with self.assertRaisesRegex(ValueError, "provenance"):
                load_checkpoint(incompatible, checkpoint)
            after = snapshot(incompatible)
            for name in STATE_ARRAYS:
                np.testing.assert_array_equal(after[name], incompatible_before[name])
            self.assertEqual(after["cursor"], incompatible_before["cursor"])
            self.assertEqual(after["sim_ms"], incompatible_before["sim_ms"])
            self.assertEqual(after["total_spikes"], incompatible_before["total_spikes"])

            corrupted = directory / "corrupted.npz"
            with np.load(checkpoint, allow_pickle=False) as saved:
                payload = {name: saved[name] for name in saved.files}
            payload["v"] = payload["v"].copy()
            payload["v"][0] += 1.0
            np.savez(corrupted, **payload)
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_checkpoint(target, corrupted)
            for name in STATE_ARRAYS:
                np.testing.assert_array_equal(getattr(target, name), before[name])
            self.assertEqual(target.cursor, before["cursor"])
            self.assertEqual(target.sim_ms, before["sim_ms"])
            self.assertEqual(target.total_spikes, before["total_spikes"])

    def test_invalid_source_state_is_rejected_before_publication(self) -> None:
        with tempfile.TemporaryDirectory(prefix="flybrain-checkpoint-") as raw:
            directory = Path(raw)
            brain = NativeBrain(toy_graph(directory))
            brain.queue_count[0] = brain.n + 1
            destination = directory / "invalid.npz"
            with self.assertRaisesRegex(ValueError, "queue counts"):
                save_checkpoint(brain, destination)
            self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
