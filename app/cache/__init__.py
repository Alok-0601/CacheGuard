"""Embedding and persistence primitives."""

from .embeddings import EmbeddingModel
from .semantic_cache import CacheResult, SemanticCache
from .store import CacheEntry, CacheStore

__all__ = ["CacheEntry", "CacheResult", "CacheStore", "EmbeddingModel", "SemanticCache"]

