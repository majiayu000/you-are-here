"""Avoid retaining historical positional pairs irrelevant to the current map."""
import os
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

import test_regressions as reg
from test_regressions import pmap


class AnswerPairStorage(unittest.TestCase):
    def test_index_does_not_index_unrelated_historical_pairs(self):
        with tempfile.TemporaryDirectory() as root:
            repo = reg.Index.make_map(self, root, "pair-storage", [
                {"question": "Repeat?", "default": "no"},
                {"id": "d0", "question": " Repeat? ", "default": "no"},
                {"id": "unique", "question": "Unique?", "default": "no"},
            ])
            history = [
                {"id": f"historical-{i}", "question": f"Old question {i}", "answer": "yes"}
                for i in range(32768)
            ]
            history += [
                {"id": "d0-1", "question": "Repeat?", "answer": "yes"},
                {"id": "d0-1", "question": "unrelated", "answer": "ignore"},
                {"id": "unique", "question": "Old wording", "answer": "old"},
                {"id": "old-id", "question": "Unique?", "answer": "newer"},
            ]
            with patch.object(pmap, "load_answers", return_value=history):
                tracemalloc.start()
                try:
                    row = pmap.index_row(repo.dir)
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
            print(f"index auxiliary peak: {peak} bytes")
            self.assertEqual(row["waits"], 1)
            self.assertLess(peak, 6 * 1024 * 1024)
            # Verify the ordinary summary command using a real saved history.
            pmap.dump_json(os.path.join(repo.out, "answers.json"), history)
            summary = repo.pmap("summary").stdout
            lines = [line for line in summary.splitlines() if line.startswith("Decision:")]
            self.assertEqual(len(lines), 1)
            self.assertIn("Repeat?", lines[0])
