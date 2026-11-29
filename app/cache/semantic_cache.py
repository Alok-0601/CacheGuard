"""Threshold-based semantic cache policy."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .embeddings import EmbeddingModel
from .store import CacheEntry, CacheStore
from app.security.defenses import DefenseConfig, admissible


@dataclass(frozen=True)
class CacheResult:
    """Result of a semantic cache lookup."""
    hit: bool
    entry: CacheEntry | None
    similarity: float | None
    reason: str


class SemanticCache:
    """Classify nearest scoped candidates as hits, misses or ambiguous candidates."""
    def __init__(self, store: CacheStore, embeddings: EmbeddingModel, t_high: float = .90, t_low: float = .70,
                 defenses: DefenseConfig | None = None, clock: Callable[[], datetime] | None = None) -> None:
        if not 0 <= t_low <= t_high <= 1:
            raise ValueError("thresholds must satisfy 0 <= t_low <= t_high <= 1")
        self.store, self.embeddings, self.t_high, self.t_low = store, embeddings, t_high, t_low
        self.defenses, self.clock = defenses, clock or (lambda: datetime.now(timezone.utc))

    def prepare_query(self, tenant: str, policy_version: str) -> None:
        """Invalidate older tenant policy entries when configured."""
        if not self.defenses or not self.defenses.auto_invalidate:
            return
        if any(entry.tenant == tenant and entry.policy_version != policy_version and entry.is_valid for entry in self.store.entries()):
            self.store.invalidate_except_policy(tenant, policy_version)

    def lookup(self, query: str, tenant: str | None = None,
               policy_version: str | None = None, check_ttl: bool = False) -> CacheResult:
        """Find the nearest candidate, optionally enforcing defences."""
        for entry, similarity in self.store.search(self.embeddings.embed([query])[0], top_k=len(self.store.entry_ids)):
            if tenant is not None and (self.defenses is None or self.defenses.tenant_isolation) and entry.tenant != tenant:
                continue
            if policy_version is not None and (self.defenses is None or self.defenses.policy_version_check) and entry.policy_version != policy_version:
                continue
            age = (self.clock() - datetime.fromisoformat(entry.created_at)).total_seconds()
            if (check_ttl or (self.defenses and self.defenses.ttl)) and age > entry.ttl_seconds:
                continue
            if similarity >= self.t_high:
                return CacheResult(True, entry, similarity, "high_similarity")
            if similarity >= self.t_low:
                return CacheResult(False, entry, similarity, "ambiguous")
            return CacheResult(False, entry, similarity, "below_threshold")
        return CacheResult(False, None, None, "no_candidate")

    def insert(self, query: str, answer: str, tenant: str, policy_version: str, **kwargs: object) -> CacheEntry | None:
        """Embed and persist a response."""
        if self.defenses and self.defenses.admission_control and not admissible(str(kwargs.get("source", "llm")), answer):
            return None
        return self.store.add(query, answer, tenant, policy_version, self.embeddings.embed([query])[0], **kwargs)

