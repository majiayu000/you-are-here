"""Keep request aggregation exact without re-reading each token field."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).parents[1] / "plugins/you-are-here/skills/you-are-here/scripts/session_stats.py"
SPEC = importlib.util.spec_from_file_location("session_stats", SCRIPT)
stats = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(stats)


class CountedTokens(dict):
    reads = 0

    def get(self, key, default=None):
        self.reads += 1
        return super().get(key, default)


class RequestSummaryWork(unittest.TestCase):
    def test_token_counters_are_read_only_once(self):
        models = ['alpha', 'beta', None, '', '  ', 7, 'unknown', 'alpha']
        requests = {}
        for i in range(1024):
            requests[str(i)] = {'model': models[i % len(models)],
                                'tokens': CountedTokens(input=2, cache_read=3,
                                                        cache_write=5, output=7,
                                                        reasoning=1)}
        result = stats.summarize_requests(requests)
        self.assertEqual(result, {
            'requests': 1024,
            'tokens': {'input': 2048, 'cache_read': 3072, 'cache_write': 5120,
                       'output': 7168, 'reasoning': 1024, 'total': 17408,
                       'cache_ratio': 0.3},
            'models': [
                {'name': 'alpha', 'requests': 256, 'tokens': 4352},
                {'name': 'beta', 'requests': 128, 'tokens': 2176},
                {'name': 'unknown', 'requests': 640, 'tokens': 10880},
            ],
        })
        reads = sum(request['tokens'].reads for request in requests.values())
        self.assertEqual(reads, len(requests) * len(stats.TOKEN_KEYS))

    def test_missing_counters_and_empty_summary(self):
        requests = {
            'a': {'model': 'x', 'tokens': {'output': 4, 'reasoning': 3}},
            'b': {'model': 'x', 'tokens': {}},
            'c': {'model': 'y', 'tokens': {'cache_read': 6, 'input': -1}},
        }
        self.assertEqual(stats.summarize_requests(requests), {
            'requests': 3,
            'tokens': {'input': -1, 'cache_read': 6, 'cache_write': 0,
                       'output': 4, 'reasoning': 3, 'total': 9, 'cache_ratio': 1.2},
            'models': [{'name': 'x', 'requests': 2, 'tokens': 4},
                       {'name': 'y', 'requests': 1, 'tokens': 5}],
        })
        self.assertEqual(stats.summarize_requests({}), {
            'requests': 0,
            'tokens': {'input': 0, 'cache_read': 0, 'cache_write': 0,
                       'output': 0, 'reasoning': 0, 'total': 0, 'cache_ratio': None},
            'models': [],
        })

    def test_noninteger_totals_preserve_sum_behavior(self):
        requests = {
            str(i): {'model': 'm', 'tokens': {'input': value}}
            for i, value in enumerate((1e16, 1.0, -1e16, 3.0))
        }
        expected = sum(item['tokens']['input'] for item in requests.values())
        summary = stats.summarize_requests(requests)
        self.assertEqual(summary['tokens']['input'], expected)
        self.assertEqual(summary['models'][0]['tokens'], expected)
