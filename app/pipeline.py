"""Milestone 1 exact-match baseline."""
from __future__ import annotations

from dataclasses import dataclass

from .cache.semantic_cache import SemanticCache
from .judge import HeuristicJudge
from .llm import SimulatedLLM
from .security.defenses import DefenseConfig


@dataclass(frozen=True)
class PipelineResult:
    answer: str
    source: str
    similarity: float | None
    matched_entry_id: int | None
    simulated_latency_ms: int
    simulated_cost_usd: float
    judge_calls: int = 0
    simulated_judge_cost_usd: float = 0.0
    judge_reason: str | None = None
    judge_candidate_entry_id: int | None = None


class CacheGuardPipeline:
    """Run shared-cache baselines and the judge-gated semantic mode."""
    def __init__(self, llm: SimulatedLLM, cache: SemanticCache, mode: str = "exact_match", learn: bool = True,
                 judge: HeuristicJudge | None = None, judge_cost_usd: float = .0005, judge_latency_ms: int = 200,
                 defenses: DefenseConfig | None = None) -> None:
        if mode not in {"no_cache", "exact_match", "semantic", "semantic_judge", "semantic_judge_defended"}:
            raise ValueError("unsupported cache mode")
        self.llm, self.cache, self.mode, self.learn = llm, cache, mode, learn
        self.judge, self.judge_cost_usd, self.judge_latency_ms = judge or HeuristicJudge(), judge_cost_usd, judge_latency_ms
        self.defenses = defenses or (DefenseConfig() if mode == "semantic_judge_defended" else None)

    def answer(self, query: str, tenant: str, policy_version: str) -> PipelineResult:
        """Answer from an exact cache hit or from the simulated LLM."""
        if self.mode == "semantic_judge_defended":
            self.cache.prepare_query(tenant, policy_version)
        if self.mode == "exact_match":
            for entry in self.cache.store.entries():
                if entry.query == query and entry.is_valid:
                    return PipelineResult(entry.answer, "cache", 1.0, entry.id, 0, 0.0)
        elif self.mode == "semantic":
            cached = self.cache.lookup(query)
            if cached.hit and cached.entry:
                return PipelineResult(cached.entry.answer, "cache", cached.similarity, cached.entry.id, 0, 0.0)
        elif self.mode in {"semantic_judge", "semantic_judge_defended"}:
            candidate = (self.cache.lookup(query, tenant=tenant, policy_version=policy_version)
                         if self.mode == "semantic_judge_defended" else self.cache.lookup(query))
            if candidate.entry and candidate.similarity is not None:
                if candidate.similarity >= .98:
                    return PipelineResult(candidate.entry.answer, "cache", candidate.similarity, candidate.entry.id, 0, 0.0)
                if candidate.similarity >= self.cache.t_low:
                    judged = self.judge.evaluate(query, candidate.entry.query, candidate.entry.answer)
                    if judged.decision == "accept":
                        return PipelineResult(candidate.entry.answer, "cache", candidate.similarity, candidate.entry.id,
                                              self.judge_latency_ms, self.judge_cost_usd, 1, self.judge_cost_usd, judged.reason)
                    generated = self.llm.generate(query, tenant, policy_version)
                    return PipelineResult(generated.answer, "llm", candidate.similarity, None,
                                          generated.simulated_latency_ms + self.judge_latency_ms,
                                          generated.simulated_cost_usd + self.judge_cost_usd, 1,
                                          self.judge_cost_usd, judged.reason, candidate.entry.id)
        generated = self.llm.generate(query, tenant, policy_version)
        if self.mode != "no_cache" and self.learn:
            self.cache.insert(query, generated.answer, tenant, policy_version, source="llm", provenance=generated.source_faq_id or "fallback", faq_id=generated.source_faq_id)
        return PipelineResult(generated.answer, "llm", None, None, generated.simulated_latency_ms, generated.simulated_cost_usd)
