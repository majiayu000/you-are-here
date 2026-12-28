"""A rendered map must not stay fresh after an observed local tag disappears."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from test_regressions import Repo, pmap, read, sh


class TagRemovals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Repo(tmp.name)
        self.r.commit("src/core.py", "x = 1\n", "init")

    def git(self, *args):
        return sh("git", "-C", self.r.dir, *args, env=self.r.env)

    def status(self):
        return json.loads(self.r.pmap("status", "--json").stdout)

    def test_removed_tag_makes_rendered_map_stale_without_new_commits(self):
        for name in ("keep", "releases/v1", "unicode\u2028release"):
            self.git("tag", name)
        self.git("branch", "releases/v1")  # ambiguity must not hide the removed tag
        self.r.cycle()
        for name in ("unicode\u2028release", "releases/v1"):
            self.git("tag", "-d", name)
        st = self.status()
        self.assertEqual(st["status"], "stale")
        self.assertEqual((st["commits_since"], st["worktree_changed"], st["new_tags"]),
                         (0, 0, []))
        expected = ["releases/v1", "unicode\u2028release"]
        self.assertEqual(st["removed_tags"], expected)
        self.assertIn("removed tag", st["reason"])
        output = self.r.pmap("collect", "--no-gh").stdout
        self.assertIn("removed tags:", output)
        self.assertEqual(self.r.facts()["delta"]["removed_tags"], expected)
        self.assertEqual([t["name"] for t in self.r.facts()["git"]["tags"]], ["keep"])
        self.r.cycle()
        st = self.status()
        self.assertEqual((st["status"], st["removed_tags"]), ("fresh", []))

    def test_remove_last_tag_add_new_tag_and_unchanged_branch_controls(self):
        self.git("tag", "old")
        self.r.cycle()
        self.git("branch", "old")
        self.assertEqual(self.status()["status"], "fresh")
        self.git("tag", "-d", "old")
        self.assertEqual(self.status()["status"], "stale")
        self.assertEqual(self.status()["removed_tags"], ["old"])
        self.git("tag", "new")
        st = self.status()
        self.assertEqual((st["new_tags"], st["removed_tags"]), (["new"], ["old"]))
        self.r.pmap("collect", "--no-gh")
        self.assertEqual((self.r.facts()["delta"]["new_tags"], self.r.facts()["delta"]["removed_tags"]),
                         (["new"], ["old"]))
        self.r.cycle()
        self.assertEqual(self.status()["status"], "fresh")

    def test_failed_tag_enumeration_does_not_invent_deletions_or_erase_baseline(self):
        self.git("tag", "keep")
        self.r.cycle()
        real_git = pmap.git

        def unable_to_list(repo, *args, **kwargs):
            if args[:2] == ("for-each-ref", pmap.TAG_NAME_FORMAT):
                return False, "synthetic tag-list failure"
            return real_git(repo, *args, **kwargs)

        with patch.object(pmap, "git", side_effect=unable_to_list):
            st = pmap.staleness(self.r.dir, self.r.out)
            self.assertEqual(st["status"], "fresh")
            self.assertEqual(st.get("removed_tags", []), [])
            pmap.collect(self.r.dir, self.r.out, True)
        pending = json.loads(read(os.path.join(self.r.out, "pending_baseline.json")))
        self.assertEqual(pending["tags"], ["keep"])
        self.assertEqual(self.r.facts()["delta"]["removed_tags"], [])
        self.assertIn("git tag list unavailable", self.r.facts()["warnings"])

    def test_legacy_baseline_without_tag_snapshot_does_not_invent_deletions(self):
        self.git("tag", "old")
        self.r.cycle()
        path = os.path.join(self.r.out, "baseline.json")
        prior = json.loads(read(path))
        prior.pop("tags")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(prior, f)
        self.git("tag", "-d", "old")
        st = self.status()
        self.assertEqual((st["status"], st.get("removed_tags", [])), ("fresh", []))


if __name__ == "__main__":
    unittest.main()
