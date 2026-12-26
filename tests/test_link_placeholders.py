"""Imported text containing NUL must not collide with link placeholders."""
import copy
import os
import unittest

import test_pmap
from test_pmap import MAP, read
from test_regressions import pmap


class LinkPlaceholderTests(unittest.TestCase):
    def test_literal_markers_and_links(self):
        render = pmap.R("https://github.com/o/app", {"abcdef1"})
        self.assertEqual(render("literal \x0030\x00"), "literal \ufffd30\ufffd")
        page = render("literal \x000\x00; `https://github.com/o/app/pull/3` #7 abcdef1")
        self.assertIn("literal \ufffd0\ufffd;", page)
        self.assertEqual(page.count('href="https://github.com/o/app/pull/3"'), 1)
        self.assertIn("<code><a ", page)
        self.assertIn('href="https://github.com/o/app/issues/7"', page)
        self.assertIn('href="https://github.com/o/app/commit/abcdef1"', page)


class RenderPlaceholderTests(unittest.TestCase):
    setUp = test_pmap.PmapTest.setUp
    tearDown = test_pmap.PmapTest.tearDown
    pmap = test_pmap.PmapTest.pmap
    write_map = test_pmap.PmapTest.write_map
    def test_render_literal_marker_in_headline(self):
        self.pmap("collect", "--no-gh")
        m = copy.deepcopy(MAP)
        m["headline"] = "trace \x009999\x00 next"
        self.write_map(m)
        self.pmap("render")
        page = read(os.path.join(self.out, "index.html"))
        self.assertIn("trace \ufffd9999\ufffd next", page)
