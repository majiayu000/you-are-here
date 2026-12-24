"""Regression coverage for duplicate questions and decision identity."""
import copy
import os
import tempfile
import unittest

from test_regressions import MAP, Repo, pmap, read


class DecisionIdentity(unittest.TestCase):
    def make_map(self, root, name, decisions):
        r = Repo(os.path.join(root, name))
        r.out = os.path.join(r.dir, ".project-map")
        r.commit("src/core.py", "x\n", "init")
        m = copy.deepcopy(MAP)
        m["project"]["name"] = name
        m["style"] = {"lang": "en"}
        m["decisions"] = decisions
        r.cycle(m)
        return r

    def test_same_question_decisions_require_distinct_answers(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.make_map(t, "matching", [
                {"id": "design", "question": "Keep layout?", "default": "no"},
                {"id": "mobile", "question": " Keep layout? ", "default": "no"},
            ])
            r.pmap("answer", "--id", "design", "--answer", "desktop")
            self.assertEqual(pmap.index_row(r.dir)["waits"], 1)
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            self.assertIn('<li class="answered" data-decision="design"', page)
            self.assertIn('<li data-decision="mobile"', page)
            self.assertEqual(sum(x.startswith("Decision:") for x in pmap.summary_records(r.dir, r.out)), 1)
            r.pmap("answer", "--id", "mobile", "--answer", "phone")
            self.assertEqual(pmap.index_row(r.dir)["waits"], 0)
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            self.assertEqual(page.count('<li class="answered"'), 2)
            self.assertIn('<b class="def">desktop</b>', page)
            self.assertIn('<b class="def">phone</b>', page)

    def test_same_question_positional_answers_and_ambiguous_recording(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.make_map(t, "matching", [
                {"question": "Keep layout?", "default": "no"},
                {"question": " Keep layout? ", "default": "no"},
            ])
            rejected = r.pmap("answer", "--question", "Keep layout?", "--answer", "ambiguous", check=False)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn("--id", rejected.stderr)
            self.assertEqual(pmap.index_row(r.dir)["waits"], 2)
            r.pmap("answer", "--id", "d0", "--question", "Keep layout?", "--answer", "first")
            self.assertEqual(pmap.index_row(r.dir)["waits"], 1)
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            self.assertIn('<li class="answered" data-decision="d0"', page)
            self.assertIn('<li data-decision="d1"', page)
            r.pmap("answer", "--id", "d1", "--answer", "second")
            self.assertEqual(pmap.index_row(r.dir)["waits"], 0)
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            self.assertIn('<b class="def">first</b>', page)
            self.assertIn('<b class="def">second</b>', page)

    def test_generated_decision_id_avoids_explicit_collisions(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.make_map(t, "matching", [
                {"question": "Keep layout?", "default": "no"},
                {"id": "d0", "question": "Keep layout?", "default": "no"},
                {"id": "d0-1", "question": "Keep layout?", "default": "no"},
            ])
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            for did in ("d0", "d0-1", "d0-2"):
                self.assertEqual(page.count(f'data-decision="{did}"'), 1)
            for did, answer, remaining in (("d0-2", "generated", 2), ("d0", "explicit", 1),
                                            ("d0-1", "suffix", 0)):
                r.pmap("answer", "--id", did, "--answer", answer)
                self.assertEqual(pmap.index_row(r.dir)["waits"], remaining)
            r.pmap("render")
            page = read(os.path.join(r.out, "index.html"))
            self.assertEqual(page.count('<li class="answered"'), 3)
            for answer in ("generated", "explicit", "suffix"):
                self.assertIn(f'<b class="def">{answer}</b>', page)
