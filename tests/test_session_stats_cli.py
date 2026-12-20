"""CLI regression for interleaved synthetic Codex turn events."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = next(Path(__file__).resolve().parents[1].glob("plugins/*/skills/*/scripts/session_stats.py"))


class SessionStatsCLI(unittest.TestCase):
    def test_late_usage_keeps_selected_turn_model(self):
        selected = "selected"
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            source.write_text("", encoding="utf-8")
            rows = [
                {"type": "event_msg", "timestamp": "2026-10-13T00:00:00Z",
                 "payload": {"type": "task_started", "turn_id": selected}},
                {"type": "turn_context", "payload": {"turn_id": selected, "model": "selected-model"}},
                {"type": "turn_context", "payload": {"turn_id": "other", "model": "other-model"}},
                {"type": "token_usage_record", "payload": {"turn_id": selected, "response_id": "r1",
                 "usage": {"input_tokens": 10, "output_tokens": 2}}},
            ]
            run.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                            "--turn", selected, "--out", str(out)], check=True, capture_output=True)
            result = json.loads(out.read_text(encoding="utf-8"))["skill_run"]
            self.assertEqual(result["requests"], 1)
            self.assertEqual(result["models"], [{"name": "selected-model", "requests": 1, "tokens": 12}])
