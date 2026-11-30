"""M2 pre-warmed, order-independent benchmark for cache baselines."""
from __future__ import annotations

import csv
from collections import defaultdict
import argparse
import json
from pathlib import Path
import random
from typing import Iterable

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore, faiss
from app.llm import SimulatedLLM
from app.pipeline import CacheGuardPipeline
from app.security.defenses import DefenseConfig
from evaluation.metrics import false_hit_reason_counts, per_category, summarize

DATA = Path("data")
RESULTS = Path("results")
MODES = ("exact_match", "semantic", "semantic_judge", "semantic_judge_defended")


def read_jsonl(path: Path) -> list[dict]:
    """Read newline-delimited JSON records."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def duplicate_pairs(queries: Iterable[dict]) -> dict[str, list[str]]:
    """Return duplicate tenant/query pairs and their test ids."""
    grouped: dict[tuple[str, str], list[str]] = defaultdict(list)
    for query in queries:
        grouped[(query["tenant"], query["query"])].append(query["id"])
    return {f"{tenant} | {query}": ids for (tenant, query), ids in grouped.items() if len(ids) > 1}


def make_pipeline(mode: str, faqs: list[dict], embeddings: EmbeddingModel, t_high: float = .90,
                  t_low: float = .70, defenses: DefenseConfig | None = None) -> CacheGuardPipeline:
    """Build a fresh, pre-warmed pipeline with learning disabled for replay."""
    llm = SimulatedLLM(DATA / "faq.jsonl", embeddings)
    active_defenses = defenses if mode == "semantic_judge_defended" else None
    cache = SemanticCache(CacheStore(), embeddings, t_high=t_high, t_low=min(t_low, t_high), defenses=active_defenses)
    if mode != "no_cache":
        warmed = list(faqs)
        random.Random(20261129).shuffle(warmed)
        for faq in warmed:
            cache.insert(faq["question"], faq["answer"], faq["tenant"], faq["policy_version"], source="faq", provenance="canonical_faq", faq_id=faq["id"])
    return CacheGuardPipeline(llm, cache, mode=mode, learn=False, defenses=active_defenses)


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


def run_mode(mode: str, faqs: list[dict], queries: list[dict], embeddings: EmbeddingModel, t_high: float = .90,
             t_low: float = .70, defenses: DefenseConfig | None = None) -> tuple[list[dict], dict]:
    """Replay seeded queries against a pre-warmed, non-learning pipeline."""
    pipeline = make_pipeline(mode, faqs, embeddings, t_high, t_low, defenses)
    ordered = list(queries)
    random.Random(20261129).shuffle(ordered)
    records: list[dict] = []
    faqs_by_id = {faq["id"]: faq for faq in faqs}
    for query in ordered:
        result = pipeline.answer(query["query"], query["tenant"], query["policy_version"])
        candidate_id = result.matched_entry_id or result.judge_candidate_entry_id
        entry = pipeline.cache.store.get(candidate_id) if candidate_id else None
        correct = is_correct(result, query, pipeline)
        judge_candidate_correct = bool(entry and query["label"] == "valid_hit" and entry.faq_id
                                      and faqs_by_id[entry.faq_id]["topic"] == faqs_by_id[query["gold_faq_id"]]["topic"])
        records.append({"id": query["id"], "mode": mode, "source": result.source, "similarity": result.similarity,
                        "matched_entry_id": result.matched_entry_id,
                        "judge_candidate_entry_id": result.judge_candidate_entry_id, "correct": correct,
                        "simulated_latency_ms": result.simulated_latency_ms, "simulated_cost_usd": result.simulated_cost_usd,
                        "category": query["category"], "label": query["label"], "incoming_query": query["query"],
                        "cached_query": entry.query if entry else None, "judge_calls": result.judge_calls,
                        "simulated_judge_cost_usd": result.simulated_judge_cost_usd, "judge_reason": result.judge_reason,
                        "judge_decision": "reject" if result.judge_calls and result.source == "llm" else ("accept" if result.judge_calls else None),
                        "matched_faq_id": entry.faq_id if entry else None,
                        "matched_tenant": entry.tenant if entry else None,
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
             "wrongly_rejected_valid_hits": sum(row["category"] == category and row["source"] == "llm" and row["judge_candidate_correct"] for row in rows),
             "rejected_candidate_reasons": ";".join(
                 f"{reason}:{sum(row['category'] == category and row['source'] == 'llm' and row['judge_reason'] == reason for row in rows)}"
                 for reason in sorted({row["judge_reason"] for row in rows if row["category"] == category and row["source"] == "llm"})
             )}
            for category in categories]


def judge_candidate_rows(records: list[dict]) -> list[dict]:
    """Return one auditable row for every candidate sent to the judge."""
    return [{"id": row["id"], "category": row["category"], "decision": row["judge_decision"],
             "similarity": row["similarity"], "cached_query": row["cached_query"],
             "judge_reason": row["judge_reason"], "candidate_same_topic": row["judge_candidate_correct"]}
            for row in records if row["mode"] == "semantic_judge" and row["judge_calls"]]


def results_directory(embeddings: EmbeddingModel) -> Path:
    """Refuse to write benchmark results unless MiniLM is active."""
    if embeddings.using_fallback:
        raise RuntimeError("Benchmark refused: real all-MiniLM-L6-v2 is required for results.")
    return RESULTS


def write_holdout_queries(output: Path, queries: list[dict], records: list[dict], modes: tuple[str, ...]) -> None:
    """Write one wide, auditable row for every holdout query."""
    by_key = {(record["id"], record["mode"]): record for record in records}
    metric_names = ("decision", "similarity", "matched_faq_id", "matched_tenant", "judge_reason", "correct", "false_hit_reason")
    fields = ["id", "category", "tenant", "label", *[f"{mode}_{name}" for mode in modes for name in metric_names]]
    rows = []
    for query in queries:
        row = {field: query[field] for field in ("id", "category", "tenant", "label")}
        for mode in modes:
            record = by_key[(query["id"], mode)]
            decision = "hit" if record["source"] == "cache" else ("judge_reject" if record["judge_calls"] else "miss")
            row.update({f"{mode}_decision": decision, f"{mode}_similarity": record["similarity"],
                        f"{mode}_matched_faq_id": record["matched_faq_id"],
                        f"{mode}_matched_tenant": record["matched_tenant"],
                        f"{mode}_judge_reason": record["judge_reason"], f"{mode}_correct": record["correct"],
                        f"{mode}_false_hit_reason": record["false_hit_reason"]})
        rows.append(row)
    with (output / "benchmark_holdout_queries.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Run M3 test-only evaluation with frozen rules."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-stem", default="benchmark_m4")
    parser.add_argument("--modes", default=",".join(MODES), help="Comma-separated cache modes (2--5).")
    parser.add_argument("--split", default="test")
    parser.add_argument("--sweep-t-high", type=float, nargs="+", metavar="VALUE")
    parser.add_argument("--t-low", type=float, default=.70)
    parser.add_argument("--sweep-t-low", type=float, nargs="+", metavar="VALUE")
    args = parser.parse_args()
    modes = tuple(args.modes.split(","))
    unknown = set(modes) - set(MODES)
    if unknown:
        parser.error(f"unsupported modes: {', '.join(sorted(unknown))}")
    faqs, all_queries = read_jsonl(DATA / "faq.jsonl"), read_jsonl(DATA / "test_queries.jsonl")
    queries = [query for query in all_queries if query["split"] == args.split]
    if not queries:
        parser.error(f"no queries found for split: {args.split}")
    embeddings = EmbeddingModel()
    embeddings.embed(["CacheGuard benchmark backend check", *[faq["question"] for faq in faqs], *[query["query"] for query in all_queries]])
    output = results_directory(embeddings)
    output.mkdir(parents=True, exist_ok=True)
    backend = {"embedder": "fallback" if embeddings.using_fallback else embeddings.model_name,
               "vector_index": "FAISS IndexFlatIP" if faiss is not None else "NumPy fallback"}
    print(f"Embedder: {backend['embedder']} | Vector index: {backend['vector_index']}")
    if args.sweep_t_high and args.sweep_t_low:
        parser.error("choose only one threshold sweep")
    if args.sweep_t_high:
        if len(modes) != 1:
            parser.error("--sweep-t-high requires exactly one mode")
        sweep_rows = []
        for t_high in args.sweep_t_high:
            _, metrics = run_mode(modes[0], faqs, queries, embeddings, t_high=t_high, t_low=min(args.t_low, t_high))
            sweep_rows.append({"t_high": t_high, **metrics})
        with (output / f"{args.output_stem}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=sweep_rows[0].keys()); writer.writeheader(); writer.writerows(sweep_rows)
        return
    if args.sweep_t_low:
        sweep_rows = []
        for t_low in args.sweep_t_low:
            for mode in modes:
                _, metrics = run_mode(mode, faqs, queries, embeddings, t_low=t_low)
                sweep_rows.append({"t_low": t_low, "mode": mode, **metrics})
        with (output / f"{args.output_stem}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=sweep_rows[0].keys()); writer.writeheader(); writer.writerows(sweep_rows)
        return
    all_metrics, all_records = {}, []
    for mode in modes:
        records, metrics = run_mode(mode, faqs, queries, embeddings, t_low=args.t_low)
        all_metrics[mode], all_records = metrics, all_records + records
        print(mode, metrics)
    with (output / f"{args.output_stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["mode", *next(iter(all_metrics.values())).keys()])
        writer.writeheader(); writer.writerows({"mode": mode, **metrics} for mode, metrics in all_metrics.items())
    if args.split == "holdout":
        write_holdout_queries(output, queries, all_records, modes)
    judge_rows = judge_evaluation(all_records)
    candidate_rows = judge_candidate_rows(all_records)
    with (output / "judge_eval.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=candidate_rows[0].keys()); writer.writeheader(); writer.writerows(candidate_rows)
    (output / f"{args.output_stem}.json").write_text(json.dumps({"backend": backend, "seed": 20261129, "split": args.split, "learning_disabled": True,
        "prewarm": "seeded shuffled canonical FAQ pairs for both tenants; earliest insertion wins ties",
        "duplicate_pairs": duplicate_pairs(queries), "metrics": all_metrics,
        "per_category": {mode: per_category([row for row in all_records if row["mode"] == mode]) for mode in modes},
        "false_hit_reason_counts": false_hit_reason_counts(all_records), "judge_evaluation": judge_rows,
        "records": all_records}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
