from __future__ import annotations

import importlib.util
import unittest

import numpy as np

HAS_EXPORT_DEPS = importlib.util.find_spec("pyarrow") is not None
if HAS_EXPORT_DEPS:
    from scripts.inspect_conditioning_circuit import partition_candidates


@unittest.skipUnless(HAS_EXPORT_DEPS, "anatomical inspector uses the isolated brain environment")
class ConditioningPartitionTests(unittest.TestCase):
    def test_seeded_partition_is_disjoint_equal_and_order_independent(self) -> None:
        pool = np.array([19, 2, 31, 7, 11, 5, 29, 13], dtype=np.int32)
        a, b = partition_candidates(pool, size=3, seed=0)
        a_repeat, b_repeat = partition_candidates(pool[::-1], size=3, seed=0)
        np.testing.assert_array_equal(a, a_repeat)
        np.testing.assert_array_equal(b, b_repeat)
        self.assertEqual(len(a), len(b))
        self.assertTrue(set(a).isdisjoint(set(b)))

    def test_partition_rejects_insufficient_or_duplicate_candidates(self) -> None:
        with self.assertRaises(ValueError):
            partition_candidates(np.array([1, 2, 2], dtype=np.int32), size=1)
        with self.assertRaises(ValueError):
            partition_candidates(np.array([1, 2, 3], dtype=np.int32), size=2)


if __name__ == "__main__":
    unittest.main()
