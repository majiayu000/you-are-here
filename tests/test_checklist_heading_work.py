"""Bound retained checklist headings to the displayed sample."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = next(Path(__file__).resolve().parents[1].glob("plugins/*/skills/*/scripts/pmap_checklist.py"))
SPEC = importlib.util.spec_from_file_location("pmap_checklist", SCRIPT)
checklist = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checklist)


class ChecklistHeadingWork(unittest.TestCase):
    def test_only_displayed_heading_text_is_materialized(self):
        class Heading:
            def __init__(self, match):
                self.match = match

            def group(self, index):
                seen.append(index)
                return self.match.group(index)

        class ObservedRegex:
            def match(self, text):
                match = original.match(text)
                return Heading(match) if match else None

        seen = []
        original = checklist.TASK_HEADING
        expected = [f"Task {i} description" for i in range(1, 9)]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.md"
            content = "".join(f"## Task {i} description\n" for i in range(1, 1025))
            path.write_text(content, encoding="utf-8")
            with patch.object(checklist, "TASK_HEADING", ObservedRegex()):
                self.assertEqual(checklist.checklist(path), (None, 1024, expected))
            self.assertEqual(len(seen), 8, "unused checklist heading text was retained")
            path.write_text(content + "- [ ] Actual checkbox\n", encoding="utf-8")
            self.assertEqual(checklist.checklist(path), (0, 1, ["Actual checkbox"]))
