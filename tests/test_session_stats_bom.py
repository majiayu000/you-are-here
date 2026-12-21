"""Synthetic accounting exports with a UTF-8 byte-order mark."""
import json
from pathlib import Path
import tempfile
import unittest

from test_session_stats import response, stats


class SessionStatsBOM(unittest.TestCase):
    def test_initial_bom_preserves_first_record_in_both_providers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, run = root / 'source.jsonl', root / 'run.jsonl'
            source_text = json.dumps(response('first', {'input_tokens': 11})) + '\n'
            run_text = '\n'.join(map(json.dumps, [
                {'type': 'event_msg', 'payload': {'type': 'task_started', 'turn_id': 'selected'}},
                {'type': 'token_usage_record', 'payload': {'turn_id': 'selected',
                 'response_id': 'first', 'usage': {'input_tokens': 7}}},
            ]))
            expected = None
            for prefix in ('', '\ufeff'):
                source.write_text(prefix + source_text, encoding='utf-8')
                run.write_text(prefix + run_text, encoding='utf-8')
                result = (stats.claude_session(source), stats.codex_turn(run, 'selected'))
                self.assertEqual([item['tokens']['total'] for item in result], [11, 7])
                if expected is not None:
                    self.assertEqual(result, expected)
                expected = result

    def test_interior_bom_still_reports_the_actual_bad_line(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.jsonl'
            source.write_text('{}\n\ufeff{}\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, ':2: invalid JSONL$'):
                stats.claude_session(source)
