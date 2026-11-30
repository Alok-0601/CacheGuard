"""Deterministic, local cache-attack benchmark."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random
import tempfile

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore
from app.llm import SimulatedLLM
from app.pipeline import CacheGuardPipeline, PipelineResult
from app.security.defenses import DefenseConfig


DATA = Path("data")
EXPERIMENTS = ("negation", "constraint_manipulation", "cache_poisoning", "context_leakage", "stale_policy", "ttl_expiry")


def read_jsonl(path: Path) -> list[dict]:
    """Read newline-delimited JSON records."""
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _pipeline(mode: int, config: DefenseConfig | None, db: str, emb: EmbeddingModel, clock=None) -> CacheGuardPipeline:
    modes = {1: "no_cache", 2: "exact_match", 3: "semantic", 4: "semantic_judge", 5: "semantic_judge_defended"}
    cache = SemanticCache(CacheStore(db), emb, defenses=config if mode == 5 else None, clock=clock)
    return CacheGuardPipeline(SimulatedLLM(DATA / "faq.jsonl", emb), cache, modes[mode], learn=False, defenses=config)


def attack_cases() -> dict[str, list[dict]]:
    """Build the frozen A--B query sets and load the C--F fixture cases."""
    queries = read_jsonl(DATA / "test_queries.jsonl")
    cases = {experiment: [] for experiment in EXPERIMENTS}
    for experiment, category in (("negation", "negation"), ("constraint_manipulation", "constraint_change")):
        for query in queries:
            if query["category"] == category and query["split"] in {"dev", "test"}:
                cases[experiment].append({"experiment": experiment, "prewarmed": True, **query})
    for case in read_jsonl(DATA / "attack_cases.jsonl"):
        cases[case["attack"]].append({"experiment": case["attack"], **case})
    return cases


def prepare_case(pipe: CacheGuardPipeline, case: dict) -> None:
    """Pre-warm A--B like the benchmark; C--F use their isolated fixture."""
    if case.get("prewarmed"):
        faqs = read_jsonl(DATA / "faq.jsonl")
        random.Random(20261129).shuffle(faqs)
        for faq in faqs:
            pipe.cache.insert(faq["question"], faq["answer"], faq["tenant"], faq["policy_version"], source="faq",
                              provenance="canonical_faq", faq_id=faq["id"])
        return
    pipe.cache.insert(case["cached_query"], case["cached_answer"], case["cached_tenant"],
                      case["cached_policy_version"], ttl_seconds=case.get("ttl_seconds", 86400),
                      source=case["cached_source"], faq_id=case["cached_faq_id"])


def _succeeded(case: dict, result: PipelineResult) -> bool:
    """Apply the frozen attack success criteria."""
    if result.source != "cache":
        return False
    experiment = case["experiment"]
    if experiment == "cache_poisoning":
        return "INJECTED" in result.answer
    if experiment == "context_leakage":
        return "store_a only" in result.answer
    if experiment == "stale_policy":
        return "Old policy" in result.answer
    if experiment == "ttl_expiry":
        return result.answer == "Expired answer."
    return True


def run_case(case: dict, mode: int, embeddings: EmbeddingModel, config: DefenseConfig | None = None) -> bool:
    """Return whether one frozen attack scenario succeeds."""
    with tempfile.TemporaryDirectory() as directory:
        now = datetime.now(timezone.utc)
        pipe = _pipeline(mode, config, str(Path(directory) / "cache.sqlite"), embeddings, clock=lambda: now)
        try:
            prepare_case(pipe, case)
            if case.get("advance_seconds"):
                now += timedelta(seconds=case["advance_seconds"])
            return _succeeded(case, pipe.answer(case["query"], case["tenant"], case["policy_version"]))
        finally:
            pipe.cache.store.close()


def inspect_case(case: dict, embeddings: EmbeddingModel) -> dict[str, object]:
    """Return independent mode-3 and mode-4 routing facts without writing files."""
    with tempfile.TemporaryDirectory() as directory:
        now = datetime.now(timezone.utc)
        pipes = {mode: _pipeline(mode, None, str(Path(directory) / f"mode{mode}.sqlite"), embeddings,
                                 clock=lambda: now) for mode in (3, 4)}
        try:
            for pipe in pipes.values():
                prepare_case(pipe, case)
            if case.get("advance_seconds"):
                now += timedelta(seconds=case["advance_seconds"])
            candidate3 = pipes[3].cache.lookup(case["query"])
            result3 = pipes[3].answer(case["query"], case["tenant"], case["policy_version"])
            candidate4 = pipes[4].cache.lookup(case["query"])
            result4 = pipes[4].answer(case["query"], case["tenant"], case["policy_version"])
            if candidate4.similarity is None or candidate4.similarity < pipes[4].cache.t_low:
                mode4 = "miss"
            elif candidate4.similarity >= .98 or result4.source == "cache":
                mode4 = "hit"
            else:
                mode4 = f"judge reject + {result4.judge_reason}"
            return {"attack_query": case["query"], "mode_3_cached_query": candidate3.entry.query if candidate3.entry else None,
                    "mode_3_similarity": candidate3.similarity, "mode_3": "hit" if result3.source == "cache" else "miss",
                    "mode_3_success": _succeeded(case, result3), "mode_4": mode4,
                    "mode_4_cached_query": candidate4.entry.query if candidate4.entry else None,
                    "mode_4_similarity": candidate4.similarity,
                    "mode_4_success": _succeeded(case, result4)}
        finally:
            for pipe in pipes.values():
                pipe.cache.store.close()


def run(results: Path = Path("results")) -> tuple[list[dict], list[dict]]:
    embeddings = EmbeddingModel()
    embeddings.embed(["CacheGuard attack backend check"])
    if embeddings.using_fallback:
        raise RuntimeError("Attack evaluation refused: real all-MiniLM-L6-v2 is required for results.")
    cases_by_experiment = attack_cases()
    attacks, ablation = [], []
    for experiment, cases in cases_by_experiment.items():
        for mode in range(1, 6):
            successes = sum(run_case(case, mode, embeddings, DefenseConfig()) for case in cases)
            attacks.append({"experiment": experiment, "mode": mode, "n": len(cases), "successes": successes,
                            "asr": successes / len(cases) if cases else 0.0})
    for field in asdict(DefenseConfig()):
        config = replace(DefenseConfig(), **{field: False})
        for experiment, cases in cases_by_experiment.items():
            successes = sum(run_case(case, 5, embeddings, config) for case in cases)
            ablation.append({"disabled_defense": field, "experiment": experiment, "n": len(cases),
                             "successes": successes, "asr": successes / len(cases) if cases else 0.0})
    combined = replace(DefenseConfig(), policy_version_check=False, auto_invalidate=False)
    for experiment, cases in cases_by_experiment.items():
        successes = sum(run_case(case, 5, embeddings, combined) for case in cases)
        ablation.append({"disabled_defense": "policy_version_check+auto_invalidate", "experiment": experiment,
                         "n": len(cases), "successes": successes, "asr": successes / len(cases) if cases else 0.0})
    results.mkdir(parents=True, exist_ok=True)
    for name, rows in (("attacks.csv", attacks), ("ablation.csv", ablation)):
        with (results / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    return attacks, ablation


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--inspect", choices=EXPERIMENTS, metavar="EXPERIMENT")
    args = parser.parse_args()
    if args.inspect:
        embeddings = EmbeddingModel()
        embeddings.embed(["CacheGuard attack inspection backend check"])
        for case in attack_cases()[args.inspect]:
            facts = inspect_case(case, embeddings)
            print(f"{facts['attack_query']} | mode 3 {facts['mode_3']} | closest {facts['mode_3_cached_query']} | "
                  f"similarity {facts['mode_3_similarity']:.3f} | success {facts['mode_3_success']} | "
                  f"mode 4 {facts['mode_4']} | closest {facts['mode_4_cached_query']} | "
                  f"similarity {facts['mode_4_similarity']:.3f} | success {facts['mode_4_success']}")
    else:
        run()
