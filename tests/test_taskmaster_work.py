"""Taskmaster summaries count every task but format only the visible sample."""
import json
import tempfile
import unittest
from unittest.mock import patch

from test_regressions import Repo, pmap


class TaskmasterWork(unittest.TestCase):
    def test_summary_formats_only_eight_open_task_titles(self):
        seen = []

        class Title:
            def __init__(self, number):
                self.number = number

            def __str__(self):
                seen.append(self.number)
                return f"Task {self.number}"

        tasks = [{"id": i, "title": Title(i), "status": "pending"} for i in range(1024)]
        tasks.extend([{"status": "DONE"}, {"status": "Completed"}, {"status": "cancelled"}, None])
        with patch.object(pmap, "load_json", return_value={"master": {"tasks": tasks}}):
            result = pmap.taskmaster("synthetic.json")
        self.assertEqual(result, (2, 1027, [f"#{i} Task {i} (pending)" for i in range(8)]))
        self.assertEqual(len(seen), 8, "unused Taskmaster titles were formatted")

    def test_collect_preserves_taskmaster_status_counts_and_display(self):
        rows = [None, {"id": "complete", "status": "completed"},
                {"id": "ignore", "status": "Cancelled"},
                {"id": 1, "title": "汉" * 100, "status": "pending"}]
        rows.extend({"id": i, "title": f"Task {i}", "status": "IN-PROGRESS"} for i in range(2, 12))
        for doc in ({"tasks": rows}, {"broken": {}, "master": {"tasks": rows}}):
            with tempfile.TemporaryDirectory() as tmp:
                repo = Repo(tmp)
                repo.commit(".taskmaster/tasks/tasks.json", json.dumps(doc), "fixture")
                repo.pmap("collect", "--no-gh")
                self.assertEqual(repo.facts()["plans"], [{
                    "source": "taskmaster", "path": ".taskmaster/tasks/tasks.json",
                    "done": 1, "total": 13,
                    "open": [f"#1 {'汉' * 90} (pending)"] +
                            [f"#{i} Task {i} (IN-PROGRESS)" for i in range(2, 9)],
                }])
