"""Keep the public log projection exact without duplicating whole commit lists."""
import sys
import tracemalloc
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
    "plugins/you-are-here/skills/you-are-here/scripts"))
from pmap_git_log import parse_commits


class LargeCommitScratch(unittest.TestCase):
    def test_large_repeated_commit_projection(self):
        files = ["\nleading filename", " embedded\nline"] + [f"src/{i:05d}.txt" for i in range(30000)]
        body = "\n" + "\0".join(files) + "\0"
        log = "\0sha1\0date\0\0first\0" + body + "\0sha2\0date\0tag\0second\0" + body
        tracemalloc.start()
        try:
            commits, paths = parse_commits(log)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(paths, set(files))
        self.assertEqual(commits, [
            dict(sha="sha1", date="date", refs="", subject="first", files=files[:30], files_total=len(files)),
            dict(sha="sha2", date="date", refs="tag", subject="second", files=files[:30], files_total=len(files)),
        ])
        print(f"large repeated commit peak {peak}")
        self.assertLess(peak, 5_000_000)

    def test_chunk_boundary_retains_newline_and_unicode(self):
        # Force chunk splits among paths, including one path straddling
        # the chunk threshold, rather than treating a chunk as a record.
        files = ["\nleading"] + [f"路径/{i:04d}/" + "x" * 250 for i in range(600)]
        body = "\n" + "\0".join(files) + "\0"
        commits, paths = parse_commits("\0sha\0date\0tag\0subject\0" + body)
        self.assertEqual(paths, set(files))
        self.assertEqual(commits[0]["files"], files[:30])
        self.assertEqual(commits[0]["files_total"], len(files))
