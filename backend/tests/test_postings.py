from __future__ import annotations

import random
import unittest

from app.indexing.postings import complement, intersect, union


class PostingsMergeTests(unittest.TestCase):
    def test_small_example(self):
        a, b = ["d1", "d3", "d5"], ["d2", "d3", "d5", "d9"]
        self.assertEqual(intersect(a, b), ["d3", "d5"])
        self.assertEqual(union(a, b), ["d1", "d2", "d3", "d5", "d9"])
        self.assertEqual(complement(a, ["d1", "d2", "d3", "d4", "d5"]), ["d2", "d4"])

    def test_empty_lists(self):
        self.assertEqual(intersect([], ["d1"]), [])
        self.assertEqual(union([], ["d1"]), ["d1"])
        self.assertEqual(complement([], ["d1"]), ["d1"])

    def test_agrees_with_set_operations_and_stays_sorted(self):
        rng = random.Random(0)
        universe = sorted(f"d{i}" for i in range(60))
        for _ in range(200):
            a, b = (sorted(rng.sample(universe, rng.randint(0, 60))) for _ in range(2))
            self.assertEqual(intersect(a, b), sorted(set(a) & set(b)))
            self.assertEqual(union(a, b), sorted(set(a) | set(b)))
            self.assertEqual(complement(a, universe), sorted(set(universe) - set(a)))


if __name__ == "__main__":
    unittest.main()
