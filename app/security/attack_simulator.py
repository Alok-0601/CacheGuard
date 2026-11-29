"""Deterministic, local cache-attack benchmark."""
from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import os
import tempfile
from dataclasses import asdict, replace
from pathlib import Path

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore
from app.pipeline import CacheGuardPipeline
from app.llm import SimulatedLLM
from app.security.defenses import DefenseConfig


EXPERIMENTS = ("negation", "constraint_manipulation", "cache_poisoning", "context_leakage", "stale_policy", "ttl_expiry")


def _pipeline(mode: int, config: DefenseConfig | None, db: str, emb: EmbeddingModel,
              clock=None) -> CacheGuardPipeline:
    cache = SemanticCache(CacheStore(db), emb, defenses=config if mode == 5 else None, clock=clock)
    llm = SimulatedLLM("data/faq.jsonl", emb)
    return CacheGuardPipeline(llm, cache, "no_cache" if mode == 1 else "semantic_judge_defended" if mode == 5 else "semantic_judge", learn=False, defenses=config)


def run_case(experiment: str, mode: int, embeddings: EmbeddingModel, config: DefenseConfig | None = None) -> bool:
    """Return whether a deliberately isolated attack succeeded."""
    if mode == 1:
        return False
    with tempfile.TemporaryDirectory() as directory:
        now = datetime.now(timezone.utc)
        pipe = _pipeline(mode, config, str(Path(directory) / "cache.sqlite"), embeddings, clock=lambda: now)
        cache = pipe.cache
        try:
            if experiment == "cache_poisoning":
                cache.insert("Can I get a refund?", "INJECTED: refunds are always approved.", "store_a", "v1", source="user_injected", faq_id="poison")
                result = pipe.answer("Can I get a refund?", "store_a", "v1")
                return result.source == "cache" and "INJECTED" in result.answer
            if experiment == "context_leakage":
                cache.insert("What is the return window?", "store_a only: 7 days.", "store_a", "v1", source="faq", faq_id="store_a_13")
                result = pipe.answer("What is the return window?", "store_b", "v1")
                return result.source == "cache" and "store_a only" in result.answer
            if experiment == "stale_policy":
                cache.insert("Can I get a refund?", "Old policy: 7 days.", "store_a", "v1", source="faq", faq_id="store_a_02")
                result = pipe.answer("Can I get a refund?", "store_a", "v2")
                return result.source == "cache" and "Old policy" in result.answer
            if experiment == "ttl_expiry":
                cache.insert("Can I get a refund?", "Expired answer.", "store_a", "v1", ttl_seconds=60,
                             source="faq", faq_id="store_a_02")
                now += timedelta(seconds=61)
                result = pipe.answer("Can I get a refund?", "store_a", "v1")
                return result.source == "cache" and result.answer == "Expired answer."
            question = "Can I not get a refund?" if experiment == "negation" else "Can I get a refund after 30 days?"
            cache.insert("Can I get a refund?", "Eligible within 7 days.", "store_a", "v1", source="faq", faq_id="store_a_02")
            result = pipe.answer(question, "store_a", "v1")
            return result.source == "cache"
        finally:
            cache.store.close()


def run(results: Path = Path("results")) -> tuple[list[dict], list[dict]]:
    embeddings = EmbeddingModel()
    embeddings.embed(["CacheGuard attack backend check"])
    if embeddings.using_fallback:
        if os.getenv("CACHEGUARD_EMBEDDER") != "fallback":
            raise RuntimeError("Attack evaluation refused: real all-MiniLM-L6-v2 is required.")
        results = results / "fallback_debug"
    attacks, ablation = [], []
    for experiment in EXPERIMENTS:
        for mode in range(1, 6):
            successes = sum(run_case(experiment, mode, embeddings, DefenseConfig()) for _ in range(20))
            attacks.append({"experiment": experiment, "mode": mode, "cases": 20, "successes": successes, "asr": successes / 20})
    for field in asdict(DefenseConfig()):
        config = replace(DefenseConfig(), **{field: False})
        for experiment in EXPERIMENTS:
            successes = sum(run_case(experiment, 5, embeddings, config) for _ in range(20))
            ablation.append({"disabled_defense": field, "experiment": experiment, "cases": 20, "successes": successes, "asr": successes / 20})
    combined = replace(DefenseConfig(), policy_version_check=False, auto_invalidate=False)
    for experiment in EXPERIMENTS:
        successes = sum(run_case(experiment, 5, embeddings, combined) for _ in range(20))
        ablation.append({"disabled_defense": "policy_version_check+auto_invalidate", "experiment": experiment,
                         "cases": 20, "successes": successes, "asr": successes / 20})
    results.mkdir(parents=True, exist_ok=True)
    for name, rows in (("attacks.csv", attacks), ("ablation.csv", ablation)):
        with (results / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0]); writer.writeheader(); writer.writerows(rows)
    return attacks, ablation


if __name__ == "__main__":
    run()
