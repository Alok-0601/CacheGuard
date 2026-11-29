"""Threshold-based semantic cache policy."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from .embeddings import EmbeddingModel
from .store import CacheEntry, CacheStore


@dataclass(frozen=True)
class CacheResult:
    """Result of a semantic cache lookup."""
    hit: bool
    entry: CacheEntry | None
    similarity: float | None
    reason: str


class SemanticCache:
    """Classify nearest scoped candidates as hits, misses or ambiguous candidates."""
    def __init__(self, store: CacheStore, embeddings: EmbeddingModel, t_high: float = .90, t_low: float = .70) -> None:
        if not 0 <= t_low <= t_high <= 1:
            raise ValueError("thresholds must satisfy 0 <= t_low <= t_high <= 1")
        self.store, self.embeddings, self.t_high, self.t_low = store, embeddings, t_high, t_low

    def lookup(self, query: str, tenant: str | None = None,
               policy_version: str | None = None, check_ttl: bool = False) -> CacheResult:
        """Find the nearest candidate, optionally enforcing defences."""
        for entry, similarity in self.store.search(self.embeddings.embed([query])[0], top_k=10):
            if tenant is not None and entry.tenant != tenant:
                continue
            if policy_version is not None and entry.policy_version != policy_version:
                continue
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(entry.created_at)).total_seconds()
            if check_ttl and age > entry.ttl_seconds:
                return CacheResult(False, entry, similarity, "expired")
            if similarity >= self.t_high:
                return CacheResult(True, entry, similarity, "high_similarity")
            if similarity >= self.t_low:
                return CacheResult(False, entry, similarity, "ambiguous")
            return CacheResult(False, entry, similarity, "below_threshold")
        return CacheResult(False, None, None, "no_candidate")

    def insert(self, query: str, answer: str, tenant: str, policy_version: str, **kwargs: object) -> CacheEntry:
        """Embed and persist a response."""
        return self.store.add(query, answer, tenant, policy_version, self.embeddings.embed([query])[0], **kwargs)

