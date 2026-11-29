from __future__ import annotations

from pathlib import Path
import tempfile

import numpy as np

from app.cache.embeddings import EmbeddingModel
from app.cache.semantic_cache import SemanticCache
from app.cache.store import CacheStore
from app.llm import SimulatedLLM
from app.pipeline import CacheGuardPipeline
from app.judge import HeuristicJudge


class TinyEmbedder:
    def embed(self, texts: list[str]) -> np.ndarray:
        mapping = {"refund": [1., 0.], "refund repeat": [.9, .435889], "delivery": [0., 1.]}
        return np.asarray([mapping.get(text, [0.7, 0.7]) for text in texts], dtype=np.float32)


def test_embedding_normalisation() -> None:
    vectors = EmbeddingModel()._hash_embed(["refund status", "delivery tracking"])
    assert vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)


def test_sqlite_faiss_round_trip_and_rebuild() -> None:
    with tempfile.TemporaryDirectory() as directory:
        store = CacheStore(str(Path(directory) / "cache.sqlite"))
        store.add("refund", "answer", "store_a", "v1", np.array([1., 0.], dtype=np.float32))
        assert store.search(np.array([1., 0.], dtype=np.float32))[0][0].answer == "answer"
        store.rebuild_index()
        assert store.search(np.array([1., 0.], dtype=np.float32))[0][1] == 1.0
        store.close()


def test_semantic_cache_exact_and_optional_scope() -> None:
    cache = SemanticCache(CacheStore(), TinyEmbedder(), t_high=.9, t_low=.7)
    cache.insert("refund", "answer", "store_a", "v1")
    assert cache.lookup("refund", "store_a", "v1").hit
    assert cache.lookup("refund").hit
    assert not cache.lookup("refund", tenant="store_b").hit


def test_exact_match_baseline_hits_on_second_request() -> None:
    faq_path = Path("data/faq.jsonl")
    llm = SimulatedLLM(faq_path, EmbeddingModel())
    cache = SemanticCache(CacheStore(), llm.embeddings)
    pipeline = CacheGuardPipeline(llm, cache)
    first = pipeline.answer("Can I get a refund?", "store_a", "v1")
    second = pipeline.answer("Can I get a refund?", "store_a", "v1")
    assert first.source == "llm"
    assert second.source == "cache"
    assert second.simulated_cost_usd == 0.0


def test_simulated_llm_never_sleeps_and_reports_simulated_metrics() -> None:
    llm = SimulatedLLM("data/faq.jsonl", EmbeddingModel())
    result = llm.generate("What is the return window?", "store_b", "v1")
    assert result.simulated_latency_ms == 800
    assert result.simulated_cost_usd == .002
    assert "14 days" in result.answer


def test_judge_output_schema_and_negation_rejection() -> None:
    result = HeuristicJudge().evaluate("Can I get a refund?", "Can I not get a refund?", "answer")
    assert set(result.to_dict()) == {"same_intent", "constraints_match", "answer_is_reusable", "reason", "decision"}
    assert result.decision == "reject"
    assert result.reason == "asymmetric_negation"


def test_judge_routing_boundaries() -> None:
    cache = SemanticCache(CacheStore(), TinyEmbedder(), t_high=.9, t_low=.7)
    cache.insert("refund", "answer", "store_a", "v1")
    assert cache.lookup("delivery").similarity < .70
    assert cache.lookup("refund").similarity >= .98
    assert .70 <= cache.lookup("refund repeat").similarity < .98
