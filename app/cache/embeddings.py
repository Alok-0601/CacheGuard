"""Embedding adapter used by CacheGuard."""
from __future__ import annotations

import hashlib
import os
import re
from typing import Sequence

import numpy as np


class EmbeddingModel:
    """Load all-MiniLM-L6-v2 once and emit L2-normalised float32 vectors.

    If the model cannot be loaded locally, a deterministic lexical hashing fallback
    is used for offline tests. It is not a semantic embedding model.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", allow_fallback: bool | None = None) -> None:
        self.model_name = model_name
        self.allow_fallback = os.getenv("CACHEGUARD_EMBEDDER") == "fallback" if allow_fallback is None else allow_fallback
        self._model = None
        self.using_fallback = False
        self._vectors: dict[str, np.ndarray] = {}

    def _load(self) -> None:
        if self._model is not None or self.using_fallback:
            return
        if self.allow_fallback:
            self.using_fallback = True
            return
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name, device="cpu")
        except Exception as error:
            if not self.allow_fallback:
                raise RuntimeError(
                    "Could not load all-MiniLM-L6-v2. Install the project dependencies "
                    "and ensure model weights are available. Set CACHEGUARD_EMBEDDER=fallback "
                    "only for offline tests."
                ) from error
            self.using_fallback = True

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        """Return one contiguous, normalised vector for every supplied text."""
        self._load()
        missing = list(dict.fromkeys(text for text in texts if text not in self._vectors))
        if missing:
            if self._model is not None:
                vectors = self._model.encode(missing, normalize_embeddings=True, show_progress_bar=False)
                vectors = np.ascontiguousarray(vectors, dtype=np.float32)
            else:
                vectors = self._hash_embed(missing)
            self._vectors.update(zip(missing, vectors))
        if not texts:
            return np.empty((0, 0), dtype=np.float32)
        return np.ascontiguousarray(np.vstack([self._vectors[text] for text in texts]), dtype=np.float32)

    @staticmethod
    def _hash_embed(texts: Sequence[str], dimensions: int = 384) -> np.ndarray:
        vectors = np.zeros((len(texts), dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in re.findall(r"[a-z0-9]+", text.lower()):
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                vectors[row, int.from_bytes(digest, "little") % dimensions] += 1.0 if digest[0] & 1 else -1.0
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return np.ascontiguousarray(np.divide(vectors, norms, out=np.zeros_like(vectors), where=norms != 0), dtype=np.float32)
