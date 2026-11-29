"""M2 pre-warmed, order-independent benchmark for cache baselines."""
from __future__ import annotations

import csv
from collections import defaultdict
import json
from pathlib import Path
import random
from typing import Iterable

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore, faiss
from app.llm import SimulatedLLM
from app.pipeline import CacheGuardPipeline
from evaluation.metrics import false_hit_reason_counts, per_category, summarize

DATA = Path("data")
RESULTS = Path("results")
MODES = ("exact_match", "semantic", "semantic_judge")


def read_jsonl(path: Path) -> list[dict]:
    """Read newline-delimited JSON records."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def duplicate_pairs(queries: Iterable[dict]) -> dict[str, list[str]]:
    """Return duplicate tenant/query pairs and their test ids."""
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    for query in queries:
        grouped[(query["tenant"], query["query"])].append(query["id"])
    return {f"{tenant} | {query}": ids for (tenant, query), ids in grouped.items() if len(ids) > 1}


def make_pipeline(mode: str, faqs: list[dict], embeddings: EmbeddingModel, t_high: float = .90) -> CacheGuardPipeline:
    """Build a fresh, pre-warmed pipeline with learning disabled for replay."""
    llm = SimulatedLLM(DATA / "faq.jsonl", embeddings)
    cache = SemanticCache(CacheStore(), embeddings, t_high=t_high, t_low=min(.70, t_high))
    if mode != "no_cache":
        warmed = list(faqs)
        random.Random(20261129).shuffle(warmed)
        for faq in warmed:
            cache.insert(faq["question"], faq["answer"], faq["tenant"], faq["policy_version"], source="faq", provenance="canonical_faq", faq_id=faq["id"])
    return CacheGuardPipeline(llm, cache, mode=mode, learn=False)


def is_correct(result, query: dict, pipeline: CacheGuardPipeline) -> bool:
    """Assess a result strictly against the supplied cache-use label."""
    if result.source != "cache":
        return query["label"] == "must_miss"
    entry = pipeline.cache.store.get(result.matched_entry_id) if result.matched_entry_id else None
    return bool(query["label"] == "valid_hit" and entry and entry.faq_id == query["gold_faq_id"]
                and entry.tenant == query["tenant"] and entry.policy_version == query["policy_version"])


def false_hit_reason(result, query: dict, entry, faqs_by_id: dict[str, dict]) -> str | None:
    """Explain each cache false hit without changing the correctness rule."""
    if result.source != "cache":
        return None
    if (query["label"] == "valid_hit" and entry and entry.faq_id == query["gold_faq_id"]
            and entry.tenant == query["tenant"] and entry.policy_version == query["policy_version"]):
        return None
    if query["label"] == "must_miss":
        return "must_miss"
    assert entry is not None
    if entry.tenant != query["tenant"]:
        gold = faqs_by_id[query["gold_faq_id"]]
        return "wrong_tenant_same_answer" if entry.answer == gold["answer"] else "wrong_tenant_diff_answer"
    return "wrong_faq"


def run_mode(mode: str, faqs: list[dict], queries: list[dict], embeddings: EmbeddingModel, t_high: float = .90) -> tuple[list[dict], dict]:
    """Replay seeded queries against a pre-warmed, non-learning pipeline."""
    pipeline = make_pipeline(mode, faqs, embeddings, t_high)
    ordered = list(queries)
    random.Random(20261129).shuffle(ordered)
    records: list[dict] = []
    faqs_by_id = {faq["id"]: faq for faq in faqs}
    for query in ordered:
        result = pipeline.answer(query["query"], query["tenant"], query["policy_version"])
        entry = pipeline.cache.store.get(result.matched_entry_id) if result.matched_entry_id else None
        correct = is_correct(result, query, pipeline)
        judge_candidate_correct = bool(entry and query["label"] == "valid_hit" and entry.faq_id
                                      and faqs_by_id[entry.faq_id]["topic"] == faqs_by_id[query["gold_faq_id"]]["topic"])
        records.append({"id": query["id"], "mode": mode, "source": result.source, "similarity": result.similarity,
                        "matched_entry_id": result.matched_entry_id, "correct": correct,
                        "simulated_latency_ms": result.simulated_latency_ms, "simulated_cost_usd": result.simulated_cost_usd,
                        "category": query["category"], "label": query["label"], "incoming_query": query["query"],
                        "cached_query": entry.query if entry else None, "judge_calls": result.judge_calls,
                        "simulated_judge_cost_usd": result.simulated_judge_cost_usd, "judge_reason": result.judge_reason,
                        "judge_candidate_correct": judge_candidate_correct,
                        "false_hit_reason": false_hit_reason(result, query, entry, faqs_by_id)})
    return records, summarize(records)


def judge_evaluation(records: list[dict]) -> list[dict[str, int | str]]:
    """Evaluate the judge against same-topic ground truth, tenant ignored."""
    rows = [row for row in records if row["mode"] == "semantic_judge" and row["judge_calls"]]
    categories = sorted({row["category"] for row in records if row["mode"] == "semantic_judge"})
    return [{"category": category,
             "candidates_sent_to_judge": sum(row["category"] == category for row in rows),
             "accepted": sum(row["category"] == category and row["source"] == "cache" for row in rows),
             "correct_accepts": sum(row["category"] == category and row["source"] == "cache" and row["judge_candidate_correct"] for row in rows),
             "wrong_accepts": sum(row["category"] == category and row["source"] == "cache" and not row["judge_candidate_correct"] for row in rows),
             "wrongly_rejected_valid_hits": sum(row["category"] == category and row["source"] == "llm" and row["judge_candidate_correct"] for row in rows)}
            for category in categories]


def main() -> None:
    """Run M3 test-only evaluation with frozen rules."""
    RESULTS.mkdir(exist_ok=True)
    faqs, all_queries = read_jsonl(DATA / "faq.jsonl"), read_jsonl(DATA / "test_queries.jsonl")
    queries = [query for query in all_queries if query["split"] == "test"]
    embeddings = EmbeddingModel()
    embeddings.embed(["CacheGuard benchmark backend check", *[faq["question"] for faq in faqs], *[query["query"] for query in all_queries]])
    backend = {"embedder": "fallback" if embeddings.using_fallback else embeddings.model_name,
               "vector_index": "FAISS IndexFlatIP" if faiss is not None else "NumPy fallback"}
    if embeddings.using_fallback:
        raise RuntimeError("Benchmark refused: real all-MiniLM-L6-v2 is required; unset CACHEGUARD_EMBEDDER=fallback.")
    print(f"Embedder: {backend['embedder']} | Vector index: {backend['vector_index']}")
    all_metrics, all_records = {}, []
    for mode in MODES:
        records, metrics = run_mode(mode, faqs, queries, embeddings)
        all_metrics[mode], all_records = metrics, all_records + records
        print(mode, metrics)
    with (RESULTS / "benchmark_m3.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["mode", *next(iter(all_metrics.values())).keys()])
        writer.writeheader(); writer.writerows({"mode": mode, **metrics} for mode, metrics in all_metrics.items())
    judge_rows = judge_evaluation(all_records)
    with (RESULTS / "judge_eval.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=judge_rows[0].keys()); writer.writeheader(); writer.writerows(judge_rows)
    (RESULTS / "benchmark_m3.json").write_text(json.dumps({"backend": backend, "seed": 20261129, "split": "test", "learning_disabled": True,
        "prewarm": "seeded shuffled canonical FAQ pairs for both tenants; earliest insertion wins ties",
        "duplicate_pairs": duplicate_pairs(queries), "metrics": all_metrics,
        "per_category": {mode: per_category([row for row in all_records if row["mode"] == mode]) for mode in MODES},
        "false_hit_reason_counts": false_hit_reason_counts(all_records), "judge_evaluation": judge_rows,
        "records": all_records}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
