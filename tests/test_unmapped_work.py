"""Bound work when the rendered unmapped file sample is already full."""
import unittest

from test_regressions import pmap


class CountedPath(str):
    reads = 0

    def __str__(self):
        CountedPath.reads += 1
        return super().__str__()


class UnmappedWork(unittest.TestCase):
    def test_sample_does_not_normalize_unshown_worktree_paths(self):
        first = [CountedPath("src/owned.py"), CountedPath("old -> misc/0.txt"),
                 CountedPath("misc/0.txt"), CountedPath("  ")]
        first += [CountedPath("misc/%d.txt" % i) for i in range(1, 40)]
        tail = [CountedPath("extra/%d.txt" % i) for i in range(10000)]
        facts = {"delta": {"unmapped_files": first, "worktree_changed": tail}}
        CountedPath.reads = 0
        self.assertEqual(pmap.unmapped_files(facts, [{"paths": ["src/**"]}]),
                         ["misc/%d.txt" % i for i in range(40)])
        self.assertEqual(CountedPath.reads, len(first))

    def test_sample_continues_across_lists_and_retains_order(self):
        facts = {"delta": {"unmapped_files": ["src/file", "old -> a", '"b"', "a"],
                           "worktree_changed": ["b", "src2/file", " c ", "  "]}}
        self.assertEqual(pmap.unmapped_files(facts, [{"paths": ["src/**"]}]),
                         ["a", "b", "src2/file", "c"])
        self.assertEqual(pmap.unmapped_files({"delta": {"unmapped_files": "ignore",
                                                        "worktree_changed": ["a"]}}, []), ["a"])
