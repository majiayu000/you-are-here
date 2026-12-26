"""Keep only the newest displayed plan records while collecting facts."""
import os
from pathlib import Path
import tempfile
import tracemalloc
import unittest

from test_regressions import Repo, pmap


class PlanWindowMemory(unittest.TestCase):
    def test_collect_retains_bounded_window_with_exact_tie_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Repo(tmp)
            repo.commit("README.md", "synthetic fixture", "init")
            root = Path(repo.dir)
            # Many eligible files, with both out-of-order times and exact ties.
            # Distinct preview strings keep discarded records meaningfully large.
            expected = []
            for i in range(1024):
                path = root / f"{i:04d}" / "tasks.md"
                path.parent.mkdir()
                path.write_text("".join(f"- [ ] {i:04d}-{j}-" + "x" * 85 + "\n"
                                        for j in range(8)), encoding="utf-8")
                stamp = 1767225600000000000 + (i % 41) * 1000000000
                os.utime(path, ns=(stamp, stamp))
                expected.append((stamp, f"{i:04d}/tasks.md"))
            wanted = [name for _, name in sorted(expected, key=lambda item: item[0],
                                                  reverse=True)[:30]]
            tracemalloc.start()
            try:
                plans = pmap.collect_plans(repo.dir)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
            self.assertEqual([plan["path"] for plan in plans], wanted)
            self.assertTrue(all(plan["done"] == 0 and plan["total"] == 8
                                and len(plan["open"]) == 8 for plan in plans))
            # The public command reads the same collection; its persisted
            # values (including paths, previews and exact mtime tie order) agree.
            repo.pmap("collect", "--no-gh")
            self.assertEqual(repo.facts()["plans"], plans)
            self.assertLess(peak, 650000, f"plan collection peak: {peak} bytes")


if __name__ == "__main__":
    unittest.main()
