from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import numpy as np

from flybrain.anatomy import AnatomyObserver
from flybrain.neural_runtime import NeuralRuntime


class AnatomyRuntimeInterfaceTests(unittest.TestCase):
    """Exercise the observer property and safe asset interface without a native graph."""

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temporary.name)
        assets: dict[str, dict] = {}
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
        (self.output_dir / "manifest.json").write_text(json.dumps({
            "schema": "flybrain.anatomy.static.v1", "schema_version": 1, "available": True,
            "neuron_count": 3, "placed_count": 2, "unplaced_count": 1,
            "categories": [{"index": 0, "label": "brain"}, {"index": 1, "label": "optic"}],
            "assets": assets,
        }), encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_runtime_exposes_observer_property_sparse_activity_and_only_manifest_assets(self) -> None:
        observer = AnatomyObserver(self.output_dir)
        runtime = NeuralRuntime.__new__(NeuralRuntime)
        runtime._anatomy = observer
        runtime._anatomy_error = "anatomy unavailable"
        runtime._anatomy_activity = observer.summarize(
            np.array([2, 3, 0], dtype=np.int32), sample_id=9, trial_id=4, sim_time_s=0.18
        )
        runtime._state = {"status": "ready", "paused": False, "stepping": True}
        runtime._lock = threading.RLock()

        with patch("flybrain.anatomy.DEFAULT_OUTPUT_DIR", self.output_dir):
            manifest = runtime.get_anatomy_manifest()
            self.assertIsInstance(manifest, dict)
            self.assertEqual(manifest["placed_count"], 2)
            activity = runtime.get_anatomy_activity()
            self.assertEqual(activity["active"], {"graph_indices": [0, 1], "spike_counts": [2, 3]})
            self.assertEqual((activity["runtime_status"], activity["paused"], activity["stepping"]),
                             ("ready", False, True))
            self.assertEqual(runtime.get_anatomy_asset("positions.f32"),
                             (self.output_dir / "positions.f32").read_bytes())
            for unsafe in ("../positions.f32", "manifest.json", "positions.f32/../body_ids.u64"):
                with self.subTest(path=unsafe):
                    with self.assertRaisesRegex(ValueError, "unknown anatomical asset"):
                        runtime.get_anatomy_asset(unsafe)


if __name__ == "__main__":
    unittest.main()
