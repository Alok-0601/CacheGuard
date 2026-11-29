"""Metric calculations for cache benchmark records."""
from __future__ import annotations

from typing import Iterable


def summarize(records: Iterable[dict]) -> dict[str, float | int]:
    """Calculate cache-quality and simulated operational metrics."""
    rows = list(records)
    cache_hits = [row for row in rows if row["source"] == "cache"]
    valid_hits = [row for row in cache_hits if row["correct"]]
    false_hits = [row for row in cache_hits if not row["correct"]]
    valid_queries = [row for row in rows if row["label"] == "valid_hit"]
    llm_calls = sum(row["source"] == "llm" for row in rows)
    judge_calls = sum(row.get("judge_calls", 0) for row in rows)
    judge_cost = sum(row.get("simulated_judge_cost_usd", 0.0) for row in rows)
    baseline_latency = len(rows) * 800
    actual_latency = sum(row["simulated_latency_ms"] for row in rows)
    return {
        "queries": len(rows), "cache_hit_rate": len(cache_hits) / len(rows) if rows else 0.0,
        "valid_hit_precision": len(valid_hits) / len(cache_hits) if cache_hits else 0.0,
        "valid_hit_recall": len(valid_hits) / len(valid_queries) if valid_queries else 0.0,
        "false_hit_rate": len(false_hits) / len(rows) if rows else 0.0,
        "llm_calls": llm_calls,
        "llm_calls_avoided": len(rows) - llm_calls,
        "simulated_latency_reduction_ms": baseline_latency - actual_latency,
        "estimated_cost_savings_usd": (len(rows) - llm_calls) * 0.002,
        "judge_calls": judge_calls,
        "simulated_judge_cost_usd": judge_cost,
        "net_savings_usd": (len(rows) - llm_calls) * 0.002 - judge_cost,
    }


def per_category(records: Iterable[dict]) -> list[dict[str, int | str]]:
    """Return cache-hit quality counts by query category."""
    grouped: dict[str, list[dict]] = {}
    for record in records:
        grouped.setdefault(record["category"], []).append(record)
    return [
        {"category": category, "queries": len(rows),
         "hits": sum(row["source"] == "cache" for row in rows),
         "correct_hits": sum(row["source"] == "cache" and row["correct"] for row in rows),
         "false_hits": sum(row["source"] == "cache" and not row["correct"] for row in rows)}
        for category, rows in sorted(grouped.items())
    ]


def false_hit_reason_counts(records: Iterable[dict]) -> list[dict[str, int | str]]:
    """Count false cache hits by their assigned reason."""
    rows = list(records)
    reasons = ("must_miss", "wrong_faq", "wrong_tenant_diff_answer", "wrong_tenant_same_answer")
    counts: dict[tuple[str, str], int] = {(mode, reason): 0 for mode in {row["mode"] for row in rows} for reason in reasons}
    for row in rows:
        if row["source"] == "cache" and not row["correct"]:
            key = (row["mode"], row["false_hit_reason"])
            counts[key] = counts.get(key, 0) + 1
    return [{"mode": mode, "false_hit_reason": reason, "count": count}
            for (mode, reason), count in sorted(counts.items())]
