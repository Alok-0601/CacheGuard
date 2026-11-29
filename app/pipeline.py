"""Milestone 1 exact-match baseline."""
from __future__ import annotations

from dataclasses import dataclass

from .cache.semantic_cache import SemanticCache
from .llm import SimulatedLLM


@dataclass(frozen=True)
class PipelineResult:
    answer: str
    source: str
    similarity: float | None
    matched_entry_id: int | None
    simulated_latency_ms: int
    simulated_cost_usd: float


class CacheGuardPipeline:
    """Run the no-cache, exact-match, and semantic M2 baseline modes."""
    def __init__(self, llm: SimulatedLLM, cache: SemanticCache, mode: str = "exact_match", learn: bool = True) -> None:
        if mode not in {"no_cache", "exact_match", "semantic"}:
            raise ValueError("M2 supports no_cache, exact_match, and semantic")
        self.llm, self.cache, self.mode, self.learn = llm, cache, mode, learn

    def answer(self, query: str, tenant: str, policy_version: str) -> PipelineResult:
        """Answer from an exact cache hit or from the simulated LLM."""
        if self.mode == "exact_match":
            for entry in self.cache.store.entries():
                if entry.query == query and entry.tenant == tenant and entry.policy_version == policy_version and entry.is_valid:
                    return PipelineResult(entry.answer, "cache", 1.0, entry.id, 0, 0.0)
        elif self.mode == "semantic":
            cached = self.cache.lookup(query, tenant, policy_version)
            if cached.hit and cached.entry:
                return PipelineResult(cached.entry.answer, "cache", cached.similarity, cached.entry.id, 0, 0.0)
        generated = self.llm.generate(query, tenant, policy_version)
        if self.mode != "no_cache" and self.learn:
            self.cache.insert(query, generated.answer, tenant, policy_version, source="llm", provenance=generated.source_faq_id or "fallback", faq_id=generated.source_faq_id)
        return PipelineResult(generated.answer, "llm", None, None, generated.simulated_latency_ms, generated.simulated_cost_usd)
