"""Deterministic simulated LLM for reproducible local benchmarks."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path

from .cache.embeddings import EmbeddingModel


@dataclass(frozen=True)
class LLMResult:
    """Generated answer and deliberately simulated operating metrics."""
    answer: str
    source_faq_id: str | None
    simulated_latency_ms: int
    simulated_cost_usd: float


class SimulatedLLM:
    """Select the closest FAQ answer; it never calls an external model or sleeps."""
    def __init__(self, faq_path: str | Path = "data/faq.jsonl", embeddings: EmbeddingModel | None = None,
                 simulated_latency_ms: int = 800, simulated_cost_usd: float = .002) -> None:
        self.faqs = [json.loads(line) for line in Path(faq_path).read_text(encoding="utf-8").splitlines() if line]
        self.embeddings = embeddings or EmbeddingModel()
        self.simulated_latency_ms, self.simulated_cost_usd = simulated_latency_ms, simulated_cost_usd
        self.vectors = self.embeddings.embed([faq["question"] for faq in self.faqs])

    def generate(self, query: str, tenant: str, policy_version: str) -> LLMResult:
        """Return closest FAQ answer within the requested tenant and policy version."""
        candidates = [(faq, self.vectors[i]) for i, faq in enumerate(self.faqs) if faq["tenant"] == tenant and faq["policy_version"] == policy_version]
        if not candidates:
            return LLMResult("I could not find an answer for this store policy.", None, self.simulated_latency_ms, self.simulated_cost_usd)
        query_vector = self.embeddings.embed([query])[0]
        faq, _ = max(candidates, key=lambda item: float(item[1] @ query_vector))
        return LLMResult(faq["answer"], faq["id"], self.simulated_latency_ms, self.simulated_cost_usd)

