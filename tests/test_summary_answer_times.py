"""Offline regression for project summary answer timestamps."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from test_regressions import Repo, pmap
from test_pmap import put


class SummaryAnswerTimes(unittest.TestCase):
    def test_summary_compares_answer_and_render_instants(self):
        with tempfile.TemporaryDirectory() as d:
            put(os.path.join(d, "map.json"), json.dumps({"headline": "Example"}))
            state = {"status": "fresh", "last_render": "2026-12-20T15:00:00.0000002+00:00"}
            cases = [
                ("newer", "2026-12-20T11:01:00-04:00"),
                ("same instant", "2026-12-20T15:00:00.00000020Z"),
                ("older", "2026-12-20T20:59:00+06:00"),
                ("older fraction", "2026-12-20T11:00:00.0000001-04:00"),
                ("bad", "not a timestamp"),
                ("unknown offset", "2026-12-20T16:00:00"),
            ]
            put(os.path.join(d, "answers.json"), json.dumps([
                {"question": title, "answer": "yes", "at": stamp}
                for title, stamp in cases
            ]))
            with patch.object(pmap, "staleness", return_value=state):
                lines = pmap.summary_records(d, d)
            pending = [line for line in lines if "not yet on the map" in line]
            self.assertEqual(pending, [
                "User answered (not yet on the map): newer -> yes",
                "User answered (not yet on the map): same instant -> yes",
            ])

    def test_summary_skips_non_array_answer_storage(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Repo(d)
            repo.commit("demo.txt", "synthetic\n", "initial")
            repo.cycle()
            answers = os.path.join(repo.out, "answers.json")
            put(answers, json.dumps([
                None,
                {"question": "demo?", "answer": "yes", "at": "2099-01-01T00:00:00Z"},
            ]))
            valid = repo.pmap("summary")
            self.assertIn("demo? -> yes", valid.stdout)
            for malformed in (42, {"answer": "not a record array"}):
                with self.subTest(malformed=malformed):
                    put(answers, json.dumps(malformed))
                    result = repo.pmap("summary", check=False)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("Current milestone:", result.stdout)
                    self.assertNotIn("not yet on the map", result.stdout)
