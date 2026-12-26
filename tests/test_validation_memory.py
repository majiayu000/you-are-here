"""Validation should retain diagnostics, not a second index of every object."""
import copy
import sys
import tracemalloc
import unittest

from test_pmap import MAP, PMAP

import os
sys.path.insert(0, os.path.dirname(PMAP))
from pmap_validation import validate


class ValidationMemory(unittest.TestCase):
    def test_large_milestone_list(self):
        m = copy.deepcopy(MAP)
        m["milestones"] = [{"name": "synthetic", "status": "future"} for _ in range(20000)]
        tracemalloc.start()
        try:
            errors = validate(m)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(errors, [])
        print(f"validation peak bytes={peak}")
        self.assertLess(peak, 256 * 1024)

    def test_shape_errors_precede_field_errors(self):
        m = {"project": {"name": "demo"}, "next_step": {"title": "next"},
             "parts": [{}, 42, {"id": "a", "name": "A", "status": "done", "inferred": True}, None],
             "milestones": [{"status": "future"}, "invalid"]}
        errors = validate(m)
        self.assertEqual(errors[:2], ["parts[1]: must be an object", "parts[3]: must be an object"])
        self.assertLess(errors.index("milestones[1]: must be an object"),
                        errors.index("milestones[0].name: required str"))
        m["parts"] = [None]
        self.assertIn("parts: at least one part", validate(m))
