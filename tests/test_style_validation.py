"""Optional style must render consistently with validation."""
import copy
import os
import unittest

import test_pmap
from test_pmap import MAP, read


class StyleValidation(unittest.TestCase):
    setUp = test_pmap.PmapTest.setUp
    tearDown = test_pmap.PmapTest.tearDown
    pmap = test_pmap.PmapTest.pmap
    write_map = test_pmap.PmapTest.write_map

    def test_null_style_uses_same_default_as_omitted(self):
        self.pmap("collect", "--no-gh")
        for style in (None, {}):
            with self.subTest(style=style):
                m = copy.deepcopy(MAP)
                m["style"] = style
                self.write_map(m)
                self.pmap("validate")
                self.pmap("render")
                page = read(os.path.join(self.out, "index.html"))
                self.assertIn("finish parser", page)

    def test_nonstring_style_fields_are_rejected_before_render(self):
        self.pmap("collect", "--no-gh")
        for field, value in (("lang", ["en"]), ("accent", 123),
                             ("theme", {"name": "dark"})):
            m = copy.deepcopy(MAP)
            m["style"] = {field: value}
            self.write_map(m)
            for command in ("validate", "render"):
                with self.subTest(field=field, command=command):
                    result = self.pmap(command, check=False)
                    self.assertEqual(result.returncode, 1, result.stdout)
                    self.assertIn(f"style.{field}: must be str", result.stdout)
                    self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.out, "index.html")))
