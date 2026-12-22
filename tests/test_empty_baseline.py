"""A map saved before the first commit covers no history."""
import json
import tempfile
import unittest

from test_regressions import Repo


class EmptyBaseline(unittest.TestCase):
    def test_first_import_after_an_empty_map_ignores_commit_dates(self):
        with tempfile.TemporaryDirectory() as t:
            r = Repo(t)
            r.cycle()
            r.commit("src/core.py", "x = 1\n", "import", date="2020-01-01T00:00:00+00:00")
            st = json.loads(r.pmap("status", "--json").stdout)
            with self.subTest("status"):
                self.assertEqual((st["status"], st["commits_since"]), ("stale", 1))
            r.pmap("collect", "--no-gh")
            facts = r.facts()
            self.assertEqual([c["subject"] for c in facts["git"]["commits"]], ["import"])
            self.assertEqual(facts["delta"]["touched_parts"], {"core": 1})
            self.assertFalse(any("falling back to commit dates" in w for w in facts["warnings"]))
            r.pmap("render")
            self.assertEqual(json.loads(r.pmap("status", "--json").stdout)["status"], "fresh")
            r.pmap("collect", "--no-gh")
            self.assertEqual(r.facts()["git"]["commits"], [])


if __name__ == "__main__":
    unittest.main()
