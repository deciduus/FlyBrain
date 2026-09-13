"""Body-runtime tests for the whole-organism checkpoint (FlyGym body, controller, toy damped brain).

Run with the body environment: .runtime/flygym/Scripts/python.exe -m unittest tests.test_organism_checkpoint_body
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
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
try:
    import flygym  # noqa: F401
    import mujoco  # noqa: F401
    BODY_PRESENT = True
except ImportError:
    BODY_PRESENT = False
RUNTIME_PRESENT = probe.PINNED_DLL.is_file() and KERNEL.is_file() and probe.kernel_matches_source(KERNEL)


@unittest.skipUnless(BODY_PRESENT, "FlyGym body runtime required")
@unittest.skipUnless(RUNTIME_PRESENT, f"pinned native kernel and a source-bound damped kernel required: {KERNEL}")
class OrganismCheckpointBodyTests(unittest.TestCase):
    def test_body_controller_and_toy_brain_resume_exactly_with_pending_observation(self):
        from flybrain.organism_checkpoint import load_organism_checkpoint, read_manifest, save_organism_checkpoint, unpack_pending_observation

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-body-") as raw:
            directory = Path(raw)
            body = probe.make_body()
            toy = probe.make_toy_organism(directory, KERNEL)
            signal = np.asarray(probe.BODY_SIGNAL, dtype=np.float64)
            for _ in range(probe.BODY_PREFIX_STEPS):
                probe.step_embodied(body, toy, signal)
            self.assertGreater(body["sim"].mj_data.ncon, 0)
            at_save = probe.embodied_digests(body, toy)
            path = save_organism_checkpoint(directory / "embodied.npz", brain=toy["brain"], damping=toy["damping"],
                                            decoder=toy["decoder"], controller=body["controller"], body=body["sim"],
                                            reader=body["reader"], world=probe.BODY_WORLD, kernel_binary=KERNEL)
            manifest = read_manifest(path)
            self.assertEqual(manifest["present_sections"], ["body", "controller", "damping", "decoder", "neural", "world"])
            self.assertEqual(manifest["clock"]["body_time_s"], float(body["sim"].mj_data.time))
            suffix, first_observation = probe.run_embodied_suffix(body, toy, probe.BODY_SUFFIX_STEPS)
            final = probe.embodied_digests(body, toy)

            restored_body = probe.make_body()
            restored_toy = probe.make_toy_organism(directory / "restored", KERNEL)
            with self.assertRaisesRegex(ValueError, "both be present or both absent"):
                load_organism_checkpoint(path, brain=restored_toy["brain"], damping=restored_toy["damping"],
                                         decoder=restored_toy["decoder"], controller=restored_body["controller"],
                                         world=probe.BODY_WORLD, kernel_binary=KERNEL)
            result = load_organism_checkpoint(path, brain=restored_toy["brain"], damping=restored_toy["damping"],
                                              decoder=restored_toy["decoder"], controller=restored_body["controller"],
                                              body=restored_body["sim"], world=probe.BODY_WORLD, kernel_binary=KERNEL)
            self.assertEqual(result.restored_sections, ("neural", "damping", "decoder", "controller", "body", "world"))
            self.assertEqual(probe.embodied_digests(restored_body, restored_toy), at_save)
            self.assertIsNotNone(result.pending_observation)

            pending = unpack_pending_observation(result.pending_observation)
            for name, left, right in zip(("thorax_z", "tarsus5_z", "forces", "heading"), first_observation, pending):
                np.testing.assert_array_equal(np.asarray(left), np.asarray(right), err_msg=name)
            restored_suffix, _ = probe.run_embodied_suffix(restored_body, restored_toy, probe.BODY_SUFFIX_STEPS, pending)
            self.assertEqual(restored_suffix, suffix)
            self.assertEqual(probe.embodied_digests(restored_body, restored_toy), final)

    def test_plain_restore_reads_a_one_step_newer_observation(self):
        """Without the stored pending observation, the first post-restore read differs by one physics step."""

        from flybrain.organism_checkpoint import load_organism_checkpoint, save_organism_checkpoint

        with tempfile.TemporaryDirectory(prefix="flybrain-organism-body-") as raw:
            directory = Path(raw)
            body = probe.make_body()
            toy = probe.make_toy_organism(directory, KERNEL)
            signal = np.asarray(probe.BODY_SIGNAL, dtype=np.float64)
            for _ in range(probe.BODY_PREFIX_STEPS):
                probe.step_embodied(body, toy, signal)
            path = save_organism_checkpoint(directory / "embodied.npz", brain=toy["brain"], damping=toy["damping"],
                                            decoder=toy["decoder"], controller=body["controller"], body=body["sim"],
                                            world=probe.BODY_WORLD, kernel_binary=KERNEL)
            uninterrupted_first = probe.observation_tuple(body["reader"])

            restored_body = probe.make_body()
            restored_toy = probe.make_toy_organism(directory / "restored", KERNEL)
            result = load_organism_checkpoint(path, brain=restored_toy["brain"], damping=restored_toy["damping"],
                                              decoder=restored_toy["decoder"], controller=restored_body["controller"],
                                              body=restored_body["sim"], world=probe.BODY_WORLD, kernel_binary=KERNEL)
            self.assertIsNone(result.pending_observation)
            np.testing.assert_array_equal(probe.body_state_vector(restored_body["sim"]), probe.body_state_vector(body["sim"]))
            restored_first = probe.observation_tuple(restored_body["reader"])
            difference = probe.observation_difference(uninterrupted_first, restored_first)
            # The integration state is identical; the kinematic observation is
            # not, because the uninterrupted loop reads the forward pass from
            # the start of the last step while the restore recomputes it at
            # the end.  This is the measured non-exactness of the plain path.
            self.assertFalse(difference["thorax_z"]["exact"])
            self.assertLess(difference["thorax_z"]["max_abs_difference"], 0.01)


if __name__ == "__main__":
    unittest.main()
