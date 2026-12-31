"""Long checklist labels should not need another full-line temporary copy."""
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest.mock import patch

from test_regressions import Repo, pmap
import pmap_checklist


class Lines:
    def __init__(self, lines):
        self.lines = lines

    def __enter__(self):
        return iter(self.lines)

    def __exit__(self, *_):
        pass


class ChecklistPreviewMemory(unittest.TestCase):
    def test_parser_scratch_is_bounded_for_long_open_checkbox(self):
        # Preloaded lines isolate parser scratch from TextIOWrapper input storage.
        for unit in ("x", "汉"):
            with self.subTest(unit=unit):
                title = "Long title " + unit * 2000000
                lines = ["- [ ] " + title + "\n", "- [x] finished\n"]
                with patch.object(pmap_checklist, "open", return_value=Lines(lines), create=True):
                    tracemalloc.start()
                    try:
                        result = pmap.checklist("synthetic")
                        peak = tracemalloc.get_traced_memory()[1]
                    finally:
                        tracemalloc.stop()
                print("checkbox parser scratch bytes:", ascii(unit), peak)
                self.assertEqual(result, (1, 2, [title[:100]]))
                self.assertLess(peak, 20000)

    def test_collect_long_preview_and_fence_newline_variants(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Repo(temp)
            path = Path(repo.dir) / "tasks.md"
            title = "Long title " + "汉" * 200000
            path.write_bytes((
                "- [ ] " + title + "\r\n"
                "```md\r\n- [x] hidden\r\n```  \r\n"
                "~~~\n- [ ] hidden\n~~~\n"
                "1. [ ] remaining  \r\n"
                "- [x] finished"
            ).encode("utf-8"))
            repo.pmap("collect", "--no-gh")
            plan = repo.facts()["plans"][0]
            self.assertEqual((plan["done"], plan["total"], plan["open"]),
                             (1, 3, [title[:100], "remaining"]))
