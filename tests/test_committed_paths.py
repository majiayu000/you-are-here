"""Complete committed-path attribution, separate from the display sample."""
import os
import tempfile
import unittest

from test_regressions import Repo
from test_pmap import put, sh


class CommittedPaths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Repo(tmp.name)
        self.r.commit("src/core.py", "x = 1\n", "init")

    def test_commits_attribute_all_modules_beyond_the_display_sample(self):
        self.r.cycle()
        changed = [f"docs/page-{i:02}.md" for i in range(30)] + ["src/tail.py"]
        os.makedirs(os.path.join(self.r.dir, "docs"))
        for path in changed:
            put(os.path.join(self.r.dir, path), "synthetic content\n")
        sh("git", "-C", self.r.dir, "add", "-A")
        sh("git", "-C", self.r.dir, "commit", "-qm", "update docs and source", env=self.r.env)
        self.r.pmap("collect", "--no-gh")
        facts = self.r.facts()
        commit = facts["git"]["commits"][0]
        self.assertEqual(commit["files"], changed[:30])
        self.assertEqual(commit["files_total"], 31)
        self.assertEqual(facts["git"]["changed_files"], changed)
        self.assertEqual(facts["delta"]["touched_parts"], {"docs": 30, "core": 1})

    @unittest.skipIf(os.name == "nt", "Windows does not allow control characters in filenames")
    def test_committed_control_character_paths_are_exact(self):
        self.r.cycle()
        changed = ["src/a\tb.py", "src/line\nbreak.py", "docs/\nleading.md"]
        for path in changed:
            self.r.commit(path, "synthetic content\n", "update path")
        sh("git", "-C", self.r.dir, "commit", "--allow-empty", "-qm", "empty marker", env=self.r.env)
        self.r.pmap("collect", "--no-gh")
        facts = self.r.facts()
        self.assertEqual(facts["git"]["changed_files"], sorted(changed))
        commits = facts["git"]["commits"]
        self.assertEqual(commits[0]["subject"], "empty marker")
        self.assertEqual(commits[0]["files"], [])
        self.assertEqual(commits[0]["files_total"], 0)
        self.assertEqual([c["files"] for c in commits[1:]], [[path] for path in reversed(changed)])
        self.assertEqual(facts["delta"]["touched_parts"], {"docs": 1, "core": 2})
        self.assertEqual(facts["delta"]["unmapped_files"], [])
