"""Dependency rank layout does not rescan every edge for each node."""
import unittest

from test_regressions import pmap


class CountedEdge(dict):
    reads = 0

    def get(self, key, default=None):
        if key == "to":
            CountedEdge.reads += 1
        return super().get(key, default)


class ChainRankWork(unittest.TestCase):
    def test_large_chain_bounds_edge_reads(self):
        nodes = [{"id": str(i), "label": "Task %d" % i} for i in range(512)]
        edges = [CountedEdge({"from": str(i), "to": str(i + 1)})
                 for i in range(len(nodes) - 1)]
        CountedEdge.reads = 0
        svg = pmap.chain_row(nodes, edges, pmap.TEXT["en"], pmap.R(None, set()), {}, {})
        self.assertEqual(svg.count("<foreignObject"), len(nodes))
        self.assertEqual(svg.count('class="graph-edge'), len(edges))
        self.assertIn('x="116532"', svg)
        self.assertLessEqual(CountedEdge.reads, 2 * len(edges))

    def test_branch_join_and_earlier_only_ranks(self):
        nodes = [{"id": key, "label": key} for key in "abdc"]
        edges = [{"from": a, "to": b} for a, b in
                 [("a", "b"), ("a", "c"), ("b", "c"), ("d", "c"),
                  ("c", "d"), ("x", "a")]]
        svg = pmap.chain_row(nodes, edges, pmap.TEXT["en"], pmap.R(None, set()), {}, {})
        self.assertEqual(svg.count("<foreignObject"), 4)
        self.assertEqual(svg.count('class="graph-edge'), 5)
        # a and d have rank zero, b rank one, c rank two.
        import re
        self.assertEqual(re.findall(r'<foreignObject x="([^"]+)"', svg),
                         ["24", "252", "24", "480"])

    def test_unreachable_malformed_destination_does_not_affect_layout(self):
        nodes = [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]
        edges = [{"from": "a", "to": "b"}]
        def render(items):
            return pmap.chain_row(nodes, items, pmap.TEXT["en"], pmap.R(None, set()), {}, {})
        self.assertEqual(render(edges), render(edges + [{"from": "absent", "to": []}]))
        # The original drawing stage raises for a known source and list target.
        with self.assertRaises(TypeError):
            render(edges + [{"from": "a", "to": []}])
