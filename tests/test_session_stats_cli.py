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

    def test_missing_later_counter_keeps_latest_observed_counter(self):
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            source.write_text("", encoding="utf-8")
            rows = [
                {"type": "event_msg", "timestamp": "2026-10-13T00:00:00Z",
                 "payload": {"type": "task_started", "turn_id": "selected"}},
                {"type": "token_usage_record", "payload": {"turn_id": "selected", "response_id": "r1",
                 "usage": {"input_tokens": 3}, "turn_token_usage": {"total_tokens": 3}}},
                {"type": "token_usage_record", "payload": {"turn_id": "selected", "response_id": "r2",
                 "usage": {"input_tokens": 4}}},
            ]
            run.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                            "--turn", "selected", "--out", str(out)], check=True, capture_output=True)
            result = json.loads(out.read_text(encoding="utf-8"))["skill_run"]
            self.assertEqual(result["tokens"]["total"], 7)
            self.assertEqual(result["turn_counter_total"], 3)
            self.assertFalse(result["counter_matches"])

    def test_missing_model_labels_keep_usage_in_the_unknown_bucket(self):
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            messages = [
                {"type": "assistant", "message": {
                    "id": f"r{i}", "model": model, "usage": {"input_tokens": i},
                }}
                for i, model in enumerate((None, "", " ", "known-model"), 1)
            ]
            source.write_text("\n".join(map(json.dumps, messages)) + "\n", encoding="utf-8")
            run.write_text(json.dumps({"type": "event_msg", "timestamp": "2026-10-13T00:00:00Z",
                                       "payload": {"type": "task_started", "turn_id": "selected"}}) + "\n",
                           encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                                     "--turn", "selected", "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            original = json.loads(out.read_text(encoding="utf-8"))["original"]
            self.assertEqual(original["models"], [
                {"name": "known-model", "requests": 1, "tokens": 4},
                {"name": "unknown", "requests": 3, "tokens": 6},
            ])
            self.assertEqual(original["tokens"]["total"], 10)

    def test_late_usage_update_keeps_known_claude_model(self):
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            messages = [
                {"type": "assistant", "message": {"id": "r1", "model": "known-model", "usage": {"input_tokens": 1}}},
                {"type": "assistant", "message": {"id": "r1", "model": None, "usage": {"input_tokens": 3}}},
            ]
            source.write_text("\n".join(map(json.dumps, messages)) + "\n", encoding="utf-8")
            run.write_text(json.dumps({"type": "event_msg", "payload": {
                "type": "task_started", "turn_id": "selected"}}) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                            "--turn", "selected", "--out", str(out)], check=True, capture_output=True)
            original = json.loads(out.read_text(encoding="utf-8"))["original"]
            self.assertEqual(original["models"], [{"name": "known-model", "requests": 1, "tokens": 3}])
            self.assertEqual(original["duplicate_usage_rows"], 1)

    def test_subagent_accounting_ignores_directories_with_log_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            source.write_text("", encoding="utf-8")
            run.write_text(json.dumps({"type": "event_msg", "payload": {
                "type": "task_started", "turn_id": "selected"}}) + "\n", encoding="utf-8")
            children = source.with_suffix("") / "subagents"
            children.mkdir(parents=True)
            (children / "directory.jsonl").mkdir()
            (children / "worker.jsonl").write_text(json.dumps({"type": "assistant", "message": {
                "id": "r1", "model": "worker-model", "usage": {"input_tokens": 8},
            }}) + "\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                                     "--turn", "selected", "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            original = json.loads(out.read_text(encoding="utf-8"))["original"]
            self.assertEqual(original["subagents"], 1)
            self.assertEqual(original["models"], [{"name": "worker-model", "requests": 1, "tokens": 8}])

    def test_blank_codex_context_keeps_the_last_known_model(self):
        selected = "selected"
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            source.write_text("", encoding="utf-8")
            rows = [{"type": "event_msg", "payload": {"type": "task_started", "turn_id": selected}}]
            for i, model in enumerate(("known", None, " ", 42, "updated"), 1):
                rows.extend((
                    {"type": "turn_context", "payload": {"turn_id": selected, "model": model}},
                    {"type": "token_usage_record", "payload": {"turn_id": selected,
                     "response_id": f"r{i}", "usage": {"input_tokens": i}}},
                ))
            run.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                            "--turn", selected, "--out", str(out)], check=True, capture_output=True)
            models = json.loads(out.read_text(encoding="utf-8"))["skill_run"]["models"]
            self.assertEqual(models, [
                {"name": "known", "requests": 4, "tokens": 10},
                {"name": "updated", "requests": 1, "tokens": 5},
            ])

    def test_duplicate_codex_usage_keeps_original_request_model(self):
        selected = "selected"
        with tempfile.TemporaryDirectory() as directory:
            source, run, out = (Path(directory) / name for name in ("source.jsonl", "run.jsonl", "stats.json"))
            source.write_text("", encoding="utf-8")
            rows = [{"type": "event_msg", "payload": {"type": "task_started", "turn_id": selected}}]
            for model, response, count in (("first", "r1", 1), ("second", "r2", 2), ("second", "r1", 4)):
                rows.extend((
                    {"type": "turn_context", "payload": {"turn_id": selected, "model": model}},
                    {"type": "token_usage_record", "payload": {"turn_id": selected,
                     "response_id": response, "usage": {"input_tokens": count}}},
                ))
            run.write_text("\n".join(map(json.dumps, rows)) + "\n", encoding="utf-8")
            subprocess.run([sys.executable, str(SCRIPT), "--source", str(source), "--run", str(run),
                            "--turn", selected, "--out", str(out)], check=True, capture_output=True)
            result = json.loads(out.read_text(encoding="utf-8"))["skill_run"]
            self.assertEqual(result["models"], [
                {"name": "first", "requests": 1, "tokens": 4},
                {"name": "second", "requests": 1, "tokens": 2},
            ])
            self.assertEqual(result["duplicate_usage_rows"], 1)
