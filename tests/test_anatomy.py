from __future__ import annotations

import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from flybrain.anatomy import AnatomyObserver, export_anatomy


HAS_EXPORT_DEPS = importlib.util.find_spec("pyarrow") is not None


@unittest.skipUnless(HAS_EXPORT_DEPS, "anatomy export requires the isolated brain environment")
class AnatomyExportTests(unittest.TestCase):
    def setUp(self) -> None:
        import pyarrow.feather as feather
        import pandas as pd

        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.graph_path = root / "graph.npz"
        self.annotations_path = root / "annotations.feather"
        self.output_dir = root / "anatomy"
        np.savez(self.graph_path, ids=np.array([30, 10, 20], dtype=np.int64))
        annotations = pd.DataFrame({
            "bodyId": [10, 20, 30],
            "somaLocation": [None, np.array([20, 21, 22]), np.array([30, 31, 32])],
            "superclass": ["alpha", "alpha", "zeta"],
        })
        feather.write_feather(annotations, self.annotations_path)
        self.manifest_path = export_anatomy(
            self.graph_path, self.annotations_path, self.output_dir
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_export_preserves_graph_order_and_leaves_missing_soma_unplaced(self) -> None:
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema"], "flybrain.anatomy.static.v1")
        self.assertEqual((manifest["neuron_count"], manifest["placed_count"], manifest["unplaced_count"]),
                         (3, 2, 1))
        np.testing.assert_array_equal(
            np.fromfile(self.output_dir / "body_ids.u64", dtype="<u8"), [30, 10, 20]
        )
        np.testing.assert_array_equal(
            np.fromfile(self.output_dir / "placed_graph_indices.u32", dtype="<u4"), [0, 2]
        )
        np.testing.assert_array_equal(
            np.fromfile(self.output_dir / "positions.f32", dtype="<f4").reshape(-1, 3),
            [[30, 31, 32], [20, 21, 22]],
        )
        self.assertEqual([category["label"] for category in manifest["categories"]], ["alpha", "zeta"])
        self.assertEqual(manifest["coordinate_frame"]["registration_confirmed"], False)
        self.assertTrue(all(manifest["validation"].values()))

class AnatomyObserverTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temporary.name)
        assets = {}
        for name, filename, values in (
            ("positions", "positions.f32", np.array([[30, 31, 32], [20, 21, 22]], dtype="<f4")),
            ("placed_graph_indices", "placed_graph_indices.u32", np.array([0, 2], dtype="<u4")),
            ("body_ids", "body_ids.u64", np.array([30, 10, 20], dtype="<u8")),
            ("superclass_indices", "superclass_indices.u8", np.array([1, 0, 0], dtype="u1")),
        ):
            path = self.output_dir / filename
            values.tofile(path)
            assets[name] = {
                "path": filename,
                "dtype": values.dtype.str,
                "shape": list(values.shape),
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        manifest = {
            "schema": "flybrain.anatomy.static.v1",
            "schema_version": 1,
            "available": True,
            "neuron_count": 3,
            "placed_count": 2,
            "unplaced_count": 1,
            "categories": [{"index": 0, "label": "alpha"}, {"index": 1, "label": "zeta"}],
            "assets": assets,
        }
        (self.output_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_observer_conserves_sparse_spikes_across_categories_and_placement(self) -> None:
        observer = AnatomyObserver(self.output_dir)
        summary = observer.summarize(
            np.array([2, 3, 0], dtype=np.int32), sample_id=7, trial_id=2, sim_time_s=0.14
        )
        self.assertEqual(summary["active"], {"graph_indices": [0, 1], "spike_counts": [2, 3]})
        self.assertEqual(summary["totals"], {
            "spikes": 5,
            "active_neurons": 2,
            "placed_spikes": 2,
            "placed_active_neurons": 1,
            "unplaced_spikes": 3,
            "unplaced_active_neurons": 1,
        })
        by_label = {category["label"]: category for category in summary["categories"]}
        self.assertEqual(by_label["alpha"]["spikes"], 3)
        self.assertEqual(by_label["alpha"]["unplaced_spikes"], 3)
        self.assertEqual(by_label["zeta"]["spikes"], 2)
        self.assertTrue(all(summary["conservation"].values()))
        summary["active"]["graph_indices"].append(99)
        self.assertEqual(observer.latest()["active"]["graph_indices"], [0, 1])

    def test_observer_rejects_non_integer_negative_or_misaligned_counts(self) -> None:
        observer = AnatomyObserver(self.output_dir)
        for counts in (
            np.array([0.0, 1.0, 2.0]),
            np.array([False, True, False]),
            np.array([0, -1, 2]),
            np.array([0, 1]),
        ):
            with self.subTest(dtype=str(counts.dtype), shape=counts.shape):
                with self.assertRaises(ValueError):
                    observer.summarize(counts, sample_id=1, trial_id=0, sim_time_s=0.02)

    def test_observer_detects_asset_hash_tampering(self) -> None:
        path = self.output_dir / "superclass_indices.u8"
        values = bytearray(path.read_bytes())
        values[0] ^= 1
        path.write_bytes(values)
        with self.assertRaisesRegex(RuntimeError, "hash mismatch"):
            AnatomyObserver(self.output_dir)


if __name__ == "__main__":
    unittest.main()
