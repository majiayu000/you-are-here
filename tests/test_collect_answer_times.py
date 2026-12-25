"""Collect must use the same answer chronology as the hook summary."""
import json
import os
import tempfile
import unittest

from test_regressions import Repo
from test_pmap import put


class CollectAnswerTimes(unittest.TestCase):
    def test_collect_filters_answers_by_instant_not_spelling(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Repo(d)
            repo.commit("demo.txt", "synthetic\n", "initial")
            repo.cycle()
            state_path = os.path.join(repo.out, "state.json")
            with open(state_path, encoding="utf-8") as stream:
                state = json.load(stream)
            state["last_render"] = "2026-12-20T15:00:00.0000002+00:00"
            put(state_path, json.dumps(state))
            answers = [
                {"question": question, "answer": "yes", "at": stamp}
                for question, stamp in [
                    ("newer", "2026-12-20T11:01:00-04:00"),
                    ("same", "2026-12-20T15:00:00.00000020Z"),
                    ("older", "2026-12-20T20:59:00+06:00"),
                    ("older fraction", "2026-12-20T11:00:00.0000001-04:00"),
                    ("invalid", "not a timestamp"),
                    ("unknown offset", "2026-12-20T16:00:00"),
                ]
            ]
            put(os.path.join(repo.out, "answers.json"), json.dumps(answers))
            repo.pmap("collect", "--no-gh")
            self.assertEqual(repo.facts()["answers"], answers[:2])

    def test_collect_ignores_nonstring_timestamp_after_render(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Repo(d)
            repo.commit("demo.txt", "synthetic\n", "initial")
            repo.cycle()
            put(os.path.join(repo.out, "answers.json"), json.dumps([
                {"question": "invalid", "answer": "yes", "at": 123},
                {"question": "future", "answer": "no", "at": "2099-01-01T00:00:00Z"},
            ]))
            repo.pmap("collect", "--no-gh")
            self.assertEqual([x["question"] for x in repo.facts()["answers"]], ["future"])

    def test_first_collect_preserves_saved_answers_without_render_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Repo(d)
            repo.commit("demo.txt", "synthetic\n", "initial")
            os.makedirs(repo.out)
            answers = [{"question": "legacy", "answer": "yes"}, {"question": "new", "answer": "no", "at": "2099-01-01T00:00:00Z"}]
            put(os.path.join(repo.out, "answers.json"), json.dumps(answers))
            repo.pmap("collect", "--no-gh")
            self.assertEqual(repo.facts()["answers"], answers)
