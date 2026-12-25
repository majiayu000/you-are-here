"""Answer lookup scales with decisions plus saved answers, preserving display precedence."""
import os
import tempfile
import unittest
from unittest.mock import patch

import test_regressions as reg
from test_regressions import pmap, read


class CountedText(str):
    calls = 0

    def strip(self, *args, **kwargs):
        CountedText.calls += 1
        return super().strip(*args, **kwargs)


class AnswerLookupWork(unittest.TestCase):
    def test_index_counts_waits_without_quadratic_question_normalization(self):
        with tempfile.TemporaryDirectory() as t:
            # Create actual synthetic Git/map state; only inject counted strings into
            # the map and answer loader to measure work in the real index operation.
            repo = reg.Index.make_map(self, t, "lookup", [])
            m = pmap.load_json(os.path.join(repo.out, "map.json"))
            m["decisions"] = [
                {"id": f"qid{i}", "question": CountedText(f"Question {i}"), "default": "no"}
                for i in range(256)
            ]
            answers = [
                {"id": f"qid{i}", "question": CountedText(f"Question {i}"), "answer": "yes"}
                for i in range(0, 256, 2)
            ]
            original_load_json = pmap.load_json

            def load(path, *args, **kwargs):
                if path == os.path.join(repo.out, "map.json"):
                    return m
                return original_load_json(path, *args, **kwargs)

            with patch.object(pmap, "load_json", side_effect=load), patch.object(pmap, "load_answers", return_value=answers):
                CountedText.calls = 0
                row = pmap.index_row(repo.dir)
                self.assertEqual(row["waits"], 128)
                self.assertLessEqual(CountedText.calls, 6 * len(m["decisions"]) + 3 * len(answers))

    def test_no_decisions_does_not_index_historical_answers(self):
        with tempfile.TemporaryDirectory() as t:
            repo = reg.Index.make_map(self, t, "empty-lookup", [])
            history = [
                {"id": f"old{i}", "question": CountedText(f"Historical {i}"), "answer": "yes"}
                for i in range(4096)
            ]
            with patch.object(pmap, "load_answers", return_value=history):
                CountedText.calls = 0
                self.assertEqual(pmap.index_row(repo.dir)["waits"], 0)
                self.assertEqual(CountedText.calls, 0)
                CountedText.calls = 0
                lines = pmap.summary_records(repo.dir, repo.out)
                self.assertFalse(any(line.startswith("Decision:") for line in lines))
                self.assertEqual(CountedText.calls, 0)

    def test_latest_id_or_unique_text_and_duplicate_positional_answers(self):
        with tempfile.TemporaryDirectory() as t:
            decisions = [
                {"id": "unique", "question": "Unique", "default": "no"},
                {"question": "Repeat", "default": "no"},
                {"id": "d1", "question": " Repeat ", "default": "no"},
                {"id": "id-later", "question": "Later", "default": "no"},
            ]
            repo = reg.Index.make_map(self, t, "precedence", decisions)
            answers = [
                {"id": "unique", "question": "Old wording", "answer": "older-id"},
                {"id": "old", "question": " Unique ", "answer": "newer-text"},
                {"id": "d1-1", "question": "Repeat", "answer": "positional"},
                {"id": "d1-1", "question": "Other", "answer": "wrong positional"},
                {"question": "Repeat", "answer": "ambiguous"},
                {"question": "Later", "answer": "older-text"},
                {"id": "id-later", "answer": "newer-id"},
            ]
            pmap.dump_json(os.path.join(repo.out, "answers.json"), answers)
            self.assertEqual(pmap.index_row(repo.dir)["waits"], 1)
            repo.pmap("render")
            page = read(os.path.join(repo.out, "index.html"))
            for value in ("newer-text", "positional", "newer-id"):
                self.assertIn(f'<b class="def">{value}</b>', page)
            for value in ("older-id", "wrong positional", "ambiguous", "older-text"):
                self.assertNotIn(f'<b class="def">{value}</b>', page)
            self.assertIn('<li data-decision="d1"', page)
            self.assertEqual(sum(s.startswith("Decision:") for s in pmap.summary_records(repo.dir, repo.out)), 1)
