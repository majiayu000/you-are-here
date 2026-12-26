"""Clean checkouts can invalidate a map without adding new commits."""
import json
import tempfile
import unittest

from test_regressions import Repo, pmap, sh


class CoveredRefs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Repo(tmp.name)
        self.r.commit("src/core.py", "x = 1\n", "init")

    def test_clean_checkout_to_older_commit_makes_map_stale(self):
        self.r.commit("src/core.py", "y = 2\n", "second")
        self.r.cycle()
        self.assertEqual(pmap.staleness(self.r.dir, self.r.out)["status"], "fresh")
        sh("git", "-C", self.r.dir, "checkout", "--detach", "HEAD~1")
        st = json.loads(self.r.pmap("status", "--json").stdout)
        self.assertEqual((st["status"], st["commits_since"], st["worktree_changed"]),
                         ("stale", 0, 0))
        self.assertIn("covered refs changed", st["reason"])
        self.r.cycle()
        self.assertEqual(pmap.staleness(self.r.dir, self.r.out)["status"], "fresh")

    def test_checkout_to_commit_already_covered_by_upstream(self):
        sh("git", "-C", self.r.dir, "branch", "earlier")
        self.r.commit("src/core.py", "y = 2\n", "second")
        sh("git", "-C", self.r.dir, "branch", "--set-upstream-to=earlier")
        self.r.cycle()
        sh("git", "-C", self.r.dir, "checkout", "earlier")
        st = pmap.staleness(self.r.dir, self.r.out)
        self.assertEqual((st["status"], st["commits_since"], st["worktree_changed"]),
                         ("stale", 0, 0))
        self.assertIn("covered refs changed", st["reason"])
