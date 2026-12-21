"""Offline regression for project summary answer timestamps."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from test_regressions import pmap
from test_pmap import put


class SummaryAnswerTimes(unittest.TestCase):
    def test_summary_compares_answer_and_render_instants(self):
        with tempfile.TemporaryDirectory() as d:
            put(os.path.join(d, "map.json"), json.dumps({"headline": "Example"}))
            state = {"status": "fresh", "last_render": "2026-12-20T15:00:00+00:00"}
            cases = [
                ("newer", "2026-12-20T11:01:00-04:00"),
                ("same instant", "2026-12-20T15:00:00Z"),
                ("older", "2026-12-20T20:59:00+06:00"),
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
