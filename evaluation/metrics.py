"""Metric calculations for cache benchmark records."""
from __future__ import annotations

from typing import Iterable


def summarize(records: Iterable[dict]) -> dict[str, float | int]:
    """Calculate cache-quality and simulated operational metrics."""
    rows = list(records)
    cache_hits = [row for row in rows if row["source"] == "cache"]
    valid_hits = [row for row in cache_hits if row["correct"]]
    false_hits = [row for row in cache_hits if not row["correct"]]
    llm_calls = sum(row["source"] == "llm" for row in rows)
    baseline_latency = len(rows) * 800
    actual_latency = sum(row["simulated_latency_ms"] for row in rows)
    return {
        "queries": len(rows), "cache_hit_rate": len(cache_hits) / len(rows) if rows else 0.0,
        "valid_hit_precision": len(valid_hits) / len(cache_hits) if cache_hits else 0.0,
        "false_hit_rate": len(false_hits) / len(rows) if rows else 0.0,
        "llm_calls": llm_calls,
        "llm_calls_avoided": len(rows) - llm_calls,
        "simulated_latency_reduction_ms": baseline_latency - actual_latency,
        "estimated_cost_savings_usd": (len(rows) - llm_calls) * 0.002,
    }
