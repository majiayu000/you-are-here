"""Repository discovery must preserve the actual Git worktree path."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_hooks import HOOK
from test_pmap import MAP, PMAP, sh


class RootPaths(unittest.TestCase):
    def make_repo(self, path, marker):
        path.mkdir()
        (path / "src").mkdir()
        (path / "src" / "marker.py").write_text(marker, encoding="utf-8")
        sh("git", "init", "-q", str(path))
        sh("git", "-C", str(path), "add", ".")
        sh("git", "-C", str(path), "-c", "user.name=Test",
           "-c", "user.email=test@example.com", "commit", "-qm", marker)

    def collect(self, path):
        sh(sys.executable, PMAP, "collect", "--no-gh", str(path / "src"))
        return json.loads((path / ".project-map" / "facts.json").read_text(encoding="utf-8"))

    def hook(self, path):
        result = subprocess.run(
            [sys.executable, HOOK, "UserPromptSubmit"],
            input=json.dumps({"cwd": str(path / "src"), "prompt": "Where are we?"}),
            text=True, encoding="utf-8", capture_output=True, check=True,
        )
        return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]

    @unittest.skipIf(os.name == "nt", "Windows disallows trailing spaces and control characters in names")
    def test_collect_does_not_use_sibling_without_trailing_whitespace(self):
        for ending in (" ", "\t", "\n", "\r\n", "\n\n"):
            with self.subTest(ending=ending), tempfile.TemporaryDirectory() as tmp:
                parent = Path(tmp).resolve()
                sibling, actual = parent / "repo", parent / ("repo" + ending)
                self.make_repo(sibling, "sibling")
                self.make_repo(actual, "actual")
                facts = self.collect(actual)
                self.assertEqual(facts["git"]["root"], str(actual))
                self.assertEqual(facts["git"]["commits"][0]["subject"], "actual")
                self.assertFalse((sibling / ".project-map").exists())

    @unittest.skipIf(os.name == "nt", "Windows disallows trailing spaces and control characters in names")
    def test_hook_does_not_use_sibling_map(self):
        for ending in (" ", "\t", "\n", "\r\n", "\n\n"):
            with self.subTest(ending=ending), tempfile.TemporaryDirectory() as tmp:
                parent = Path(tmp).resolve()
                sibling, actual = parent / "repo", parent / ("repo" + ending)
                self.make_repo(sibling, "sibling")
                self.make_repo(actual, "actual")
                self.collect(sibling)
                (sibling / ".project-map" / "map.json").write_text(json.dumps(MAP), encoding="utf-8")
                sh(sys.executable, PMAP, "render", str(sibling))
                self.assertIn("no project map yet", self.hook(actual))
                self.assertIn("Answer from", self.hook(sibling))

    def test_ordinary_root_still_works(self):
        for name in ("repo", "project with spaces"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp).resolve() / name
                self.make_repo(repo, "actual")
                facts = self.collect(repo)
                self.assertTrue(Path(facts["git"]["root"]).samefile(repo))
                self.assertEqual(facts["git"]["commits"][0]["subject"], "actual")
                self.assertIn("no project map yet", self.hook(repo))
