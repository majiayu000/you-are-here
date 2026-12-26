"""Git name-only parser must retain complete attribution but bounded scratch space."""
import sys
import tracemalloc
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
    "plugins/you-are-here/skills/you-are-here/scripts"))
from pmap_git_log import parse_commits


class GitLogMemory(unittest.TestCase):
    def test_repeated_large_commits_need_only_one_commit_of_scratch(self):
        files = ["\nleading.txt"] + [f"src/file-{i}.py" for i in range(1000)]
        body = "\n" + "\0".join(files) + "\0"
        entries = []
        for i in range(100):
            entries.append(f"\0{i}\0date\0\0subject\0" + (body if i % 2 == 0 else ""))
        log = "".join(entries)
        tracemalloc.start()
        try:
            commits, paths = parse_commits(log)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(paths, set(files))
        self.assertEqual(len(commits), len(entries))
        for i, commit in enumerate(commits):
            self.assertEqual(commit, dict(sha=str(i), date="date", refs="", subject="subject",
                files=files[:30] if i % 2 == 0 else [], files_total=len(files) if i % 2 == 0 else 0))
        self.assertLess(peak, 1_500_000)


if __name__ == "__main__":
    unittest.main()
