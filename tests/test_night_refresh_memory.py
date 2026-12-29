"""Refresh preserves page bytes without copying the complete suffix twice."""
import pathlib
import sys
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "plugins/you-are-here/skills/you-are-here/scripts"))
import pmap_night_panel as panel


class RefreshPage(unittest.TestCase):
    def test_large_suffix_peak(self):
        suffix = "x" * 2097152
        page = '<html lang="en">' + panel.BEGIN + "old" + panel.END + suffix
        new = panel.BEGIN + "new" + panel.END
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "index.html"
            path.write_text(page, encoding="utf-8")
            with patch.object(panel, "night_section", return_value=new) as section:
                tracemalloc.start()
                try:
                    self.assertTrue(panel.refresh_page(d))
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
            section.assert_called_once_with(d, "en")
            self.assertEqual(path.read_text(encoding="utf-8"), '<html lang="en">' + new + suffix)
            print("refresh peak bytes", peak)
            self.assertLess(peak, len(suffix) * 3.5)

    def test_exact_normal_page_and_missing_markers(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "index.html"
            new = panel.BEGIN + "new" + panel.END
            for language, head in (("en", '<html lang="en">'), ("zh", '<html>')):
                for body in ("", "旧内容"):
                    with self.subTest(language=language, body=body):
                        path.write_text(head + panel.BEGIN + body + panel.END + "尾", encoding="utf-8")
                        with patch.object(panel, "night_section", return_value=new) as section:
                            self.assertTrue(panel.refresh_page(d))
                        section.assert_called_once_with(d, language)
                        self.assertEqual(path.read_text(encoding="utf-8"), head + new + "尾")
            for page in ("no panel", panel.BEGIN, panel.END, panel.END + panel.BEGIN):
                path.write_text(page, encoding="utf-8")
                self.assertFalse(panel.refresh_page(d))
                self.assertEqual(path.read_text(encoding="utf-8"), page)


if __name__ == "__main__":
    unittest.main()
