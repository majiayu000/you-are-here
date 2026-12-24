"""Chain node IDs must uniquely address nodes and their edges."""
import copy
import os
import re
import unittest

import test_pmap
from test_pmap import MAP, read


class ChainNodeIds(unittest.TestCase):
    setUp = test_pmap.PmapTest.setUp
    tearDown = test_pmap.PmapTest.tearDown
    pmap = test_pmap.PmapTest.pmap
    write_map = test_pmap.PmapTest.write_map
    def test_duplicate_node_ids_are_rejected_before_rendering(self):
        self.pmap("collect", "--no-gh")
        for ids in (("same", "same"), ("a", "b", "a")):
            with self.subTest(ids=ids):
                m = copy.deepcopy(MAP)
                m["chain"]["nodes"] = [{"id": key, "label": f"node {i}"}
                                       for i, key in enumerate(ids)]
                m["chain"]["edges"] = [{"from": ids[0], "to": ids[-1], "kind": "inferred"}]
                self.write_map(m)
                for command in ("validate", "render"):
                    with self.subTest(command=command):
                        result = self.pmap(command, check=False)
                        self.assertEqual(result.returncode, 1, result.stdout)
                        self.assertIn(f"chain.nodes[{len(ids)-1}].id: duplicate {ids[-1]}", result.stdout)
                self.assertFalse(os.path.exists(os.path.join(self.out, "index.html")))

    def test_unique_ids_and_same_labels_render_separate_nodes(self):
        self.pmap("collect", "--no-gh")
        m = copy.deepcopy(MAP)
        m["chain"]["nodes"] = [{"id": "a", "label": "Shared label"},
                               {"id": "b", "label": "Shared label"}]
        self.write_map(m)
        self.pmap("validate")
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn('data-from="a" data-to="b"', page)
        locations = re.findall(r'<foreignObject x="([^"]+)" y="([^"]+)"', page)
        self.assertEqual(len(locations), 2)
        self.assertEqual(len(set(locations)), 2)
