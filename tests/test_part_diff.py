"""A snapshot comparison should not scan current parts once per previous part."""
import copy
import unittest

from test_regressions import MAP, pmap


class CountedParts(list):
    def __iter__(self):
        for part in super().__iter__():
            self.visits += 1
            yield part


class PartDiff(unittest.TestCase):
    def test_removal_order_and_linear_visits(self):
        prev = copy.deepcopy(MAP)
        prev["style"] = {"lang": "en"}
        prev["parts"] = [{"id": str(i), "name": "Part " + str(i), "status": "done",
                          "inferred": True} for i in range(128)]
        cur = copy.deepcopy(prev)
        kept = [p for p in reversed(cur["parts"]) if p["id"] not in ("2", "100")]
        cur["parts"] = CountedParts(kept)
        cur["parts"].visits = 0
        marks, lines = pmap.diff_maps(prev, cur)
        self.assertEqual(marks, {})
        self.assertEqual(lines, [("not_started", "Part 2: Removed"),
                                 ("not_started", "Part 100: Removed")])
        self.assertLessEqual(cur["parts"].visits, 2 * len(kept))
        self.assertEqual(len(prev["parts"]), 128)
        self.assertEqual(len(cur["parts"]), 126)
