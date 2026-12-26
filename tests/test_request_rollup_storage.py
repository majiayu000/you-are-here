"""Aggregate request accounting without materializing per-request lists."""
import sys
import tracemalloc
import unittest
from pathlib import Path

sys.path.insert(0, str(next(Path(__file__).resolve().parents[1].glob("plugins/*/skills/*/scripts"))))
from session_stats import summarize_requests


class RequestRollupStorage(unittest.TestCase):
    def test_large_rollup_preserves_counts_and_bounds_peak(self):
        requests = {
            str(i): {"model": ("z", "a", "", None)[i % 4],
                     "tokens": {"input": 21, "cache_read": 7, "cache_write": 2,
                                "output": 5, "reasoning": 3}}
            for i in range(16000)
        }
        tracemalloc.start()
        try:
            report = summarize_requests(requests)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        print("rollup peak bytes:", peak)
        self.assertEqual(report, {
            "requests": 16000,
            "tokens": {"input": 336000, "cache_read": 112000, "cache_write": 32000,
                       "output": 80000, "reasoning": 48000, "total": 560000,
                       "cache_ratio": 7/30},
            "models": [{"name": "a", "requests": 4000, "tokens": 140000},
                       {"name": "unknown", "requests": 8000, "tokens": 280000},
                       {"name": "z", "requests": 4000, "tokens": 140000}],
        })
        self.assertLess(peak, 32000)

    def test_empty_and_missing_token_keys(self):
        self.assertEqual(summarize_requests({})["models"], [])
        result = summarize_requests({
            "x": {"model": "a", "tokens": {"input": 9, "reasoning": 20}},
            "y": {"model": "a", "tokens": {"output": 6}},
            "z": {"model": " ", "tokens": {"cache_read": 2}},
        })
        self.assertEqual(result["tokens"]["total"], 17)
        self.assertEqual(result["tokens"]["cache_ratio"], 2/11)
        self.assertEqual(result["models"], [{"name": "a", "requests": 2, "tokens": 15},
                                            {"name": "unknown", "requests": 1, "tokens": 2}])

    def test_fractional_values_retain_legacy_sum_order(self):
        from session_stats import total
        requests = {
            str(i): {"model": model, "tokens": {"input": value}}
            for i, (model, value) in enumerate([
                ("a", 1e16), ("b", 1.0), ("a", -1e16), ("b", 1.0)
            ])
        }
        actual = summarize_requests(requests)
        self.assertEqual(actual["tokens"], total([r["tokens"] for r in requests.values()]))
        self.assertEqual(actual["models"], [
            {"name": model, "requests": 2,
             "tokens": total([r["tokens"] for r in requests.values() if r["model"] == model])["total"]}
            for model in ("a", "b")
        ])
