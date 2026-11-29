"""Independently switchable cache safety controls."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DefenseConfig:
    """Mode-5 controls; defaults protect every cache operation."""

    tenant_isolation: bool = True
    policy_version_check: bool = True
    ttl: bool = True
    admission_control: bool = True
    auto_invalidate: bool = True


def admissible(source: str, answer: str) -> bool:
    """Allow only trusted, short, non-link answers into the cache."""
    return source in {"faq", "llm"} and bool(answer.strip()) and len(answer) <= 1000 and "http://" not in answer.lower() and "https://" not in answer.lower()
