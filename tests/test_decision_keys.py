"""Offline CLI regression for stable and positional decision key collisions."""
import json
import os
import tempfile
import unittest

import test_regressions as regression


class DecisionKeys(unittest.TestCase):
    def test_explicit_decision_id_wins_over_positional_alias(self):
        with tempfile.TemporaryDirectory() as t:
            r = regression.Index.make_map(self, t, "id-collision", [
                {"id": "d1", "question": "Ship?", "default": "no"},
                {"question": "Review?", "default": "no"},
                {"id": "other", "question": "Polish?", "default": "no"},
            ])
            r.pmap("answer", "--id", "d1", "--answer", "ship")
            entries = json.loads(regression.read(os.path.join(r.out, "answers.json")))
            self.assertEqual(entries[-1]["question"], "Ship?")
            self.assertEqual(regression.pmap.index_row(r.dir)["waits"], 2)
            r.pmap("answer", "--id", "d2", "--answer", "polish")
            entries = json.loads(regression.read(os.path.join(r.out, "answers.json")))
            self.assertEqual(entries[-1]["question"], "Polish?")
            self.assertEqual(entries[-1]["id"], "other")
            self.assertEqual(regression.pmap.index_row(r.dir)["waits"], 1)
            r.pmap("render")
            page = regression.read(os.path.join(r.out, "index.html"))
            self.assertIn('data-decision="d1-1" data-question="Review?"', page)
            r.pmap("answer", "--id", "d1-1", "--answer", "review")
            entries = json.loads(regression.read(os.path.join(r.out, "answers.json")))
            self.assertEqual(entries[-1]["question"], "Review?")
            self.assertEqual(regression.pmap.index_row(r.dir)["waits"], 0)
