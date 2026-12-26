"""Repeated paths in overlap lint should reuse the same compiled glob."""
import unittest
from unittest.mock import patch

from test_regressions import pmap


def map_for(parts):
    return {"parts": parts, "headline": "h",
            "next_step": {"title": "t", "owner": "agent"}}


class OverlapCompiler(unittest.TestCase):
    def test_disjoint_globs_bounded_compiler_calls(self):
        globs = ["src/features/type-%02d*.py" % n for n in range(32)]
        paths = ["src/features/subdir-%03d/file.py" % n for n in range(256)]
        m = map_for([{"id": "a", "paths": globs}, {"id": "b", "paths": paths}])
        self.assertEqual(pmap.validate({"project": {"name": "map"}, **m,
                         "parts": [dict(part, name=part["id"], status="done", inferred=True)
                                   for part in m["parts"]]}), [])
        with patch.object(pmap, "glob_regex", wraps=pmap.glob_regex) as compile_glob:
            self.assertEqual(pmap.lint(m), [])
            self.assertEqual(compile_glob.call_count, len(globs))

    def test_first_overlap_warning_order_and_lazy_compilation(self):
        m = map_for([
            {"id": "z", "paths": ["other"]},
            {"id": "a", "paths": ["src/a?.py", "src/**/*.ts"]},
            {"id": "b", "paths": ["src/file.txt", "src/a1.py", "src/nested/x.ts"]},
            {"id": "c", "paths": ["src/nested", "other/deep"]},
        ])
        expected = [
            "parts a and b: paths overlap (src/a?.py / src/a1.py); give each file one owner",
            "parts a and c: paths overlap (src/**/*.ts / src/nested); give each file one owner",
            "parts b and c: paths overlap (src/nested/x.ts / src/nested); give each file one owner",
            "parts c and z: paths overlap (other/deep / other); give each file one owner",
        ]
        with patch.object(pmap, "glob_regex", wraps=pmap.glob_regex) as compile_glob:
            self.assertEqual(pmap.lint(m), expected)
            # A new map requires a new local cache; no global retention.
            self.assertEqual(pmap.lint(m), expected)
            self.assertEqual(compile_glob.call_count, 4)
