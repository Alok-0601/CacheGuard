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
from evaluation.metrics import summarize

DATA = Path("data")
RESULTS = Path("results")
MODES = ("no_cache", "exact_match", "semantic")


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
        for faq in faqs:
            cache.insert(faq["question"], faq["answer"], faq["tenant"], faq["policy_version"], source="faq", provenance="canonical_faq", faq_id=faq["id"])
    return CacheGuardPipeline(llm, cache, mode=mode, learn=False)


def is_correct(result, query: dict, pipeline: CacheGuardPipeline) -> bool:
    """Assess a result strictly against the supplied cache-use label."""
    if result.source != "cache":
        return query["label"] == "must_miss"
    entry = pipeline.cache.store.get(result.matched_entry_id) if result.matched_entry_id else None
    return bool(query["label"] == "valid_hit" and entry and entry.faq_id == query["gold_faq_id"])


def run_mode(mode: str, faqs: list[dict], queries: list[dict], embeddings: EmbeddingModel, t_high: float = .90) -> tuple[list[dict], dict]:
    """Replay seeded queries against a pre-warmed, non-learning pipeline."""
    pipeline = make_pipeline(mode, faqs, embeddings, t_high)
    ordered = list(queries)
    random.Random(20261129).shuffle(ordered)
    records: list[dict] = []
    for query in ordered:
        result = pipeline.answer(query["query"], query["tenant"], query["policy_version"])
        records.append({"id": query["id"], "mode": mode, "source": result.source, "similarity": result.similarity,
                        "matched_entry_id": result.matched_entry_id, "correct": is_correct(result, query, pipeline),
                        "simulated_latency_ms": result.simulated_latency_ms, "simulated_cost_usd": result.simulated_cost_usd})
    return records, summarize(records)


def main() -> None:
    """Run three M2 modes and the semantic threshold sweep, saving reproducible output."""
    RESULTS.mkdir(exist_ok=True)
    faqs, queries = read_jsonl(DATA / "faq.jsonl"), read_jsonl(DATA / "test_queries.jsonl")
    embeddings = EmbeddingModel()
    embeddings.embed(["CacheGuard benchmark backend check"])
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
    sweep = []
    for threshold in [round(.50 + .05 * step, 2) for step in range(10)]:
        _, metrics = run_mode("semantic", faqs, queries, embeddings, t_high=threshold)
        sweep.append({"t_high": threshold, **metrics})
    with (RESULTS / "benchmark.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["mode", *next(iter(all_metrics.values())).keys()])
        writer.writeheader(); writer.writerows({"mode": mode, **metrics} for mode, metrics in all_metrics.items())
    with (RESULTS / "threshold_sweep.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=sweep[0].keys()); writer.writeheader(); writer.writerows(sweep)
    (RESULTS / "benchmark.json").write_text(json.dumps({"backend": backend, "seed": 20261129, "learning_disabled": True,
        "prewarm": "canonical FAQ pairs for both tenants", "duplicate_pairs": duplicate_pairs(queries), "metrics": all_metrics, "records": all_records}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
