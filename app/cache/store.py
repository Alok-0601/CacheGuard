"""SQLite metadata store with a FAISS inner-product index."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
import sqlite3

import numpy as np

if os.getenv("CACHEGUARD_EMBEDDER") == "fallback":
    faiss = None
else:
    try:
        import faiss  # type: ignore
    except ImportError:  # Allows a development environment without FAISS.
        faiss = None


@dataclass(frozen=True)
class CacheEntry:
    """A cache response together with scope, lifecycle and provenance metadata."""
    id: int
    query: str
    answer: str
    tenant: str
    policy_version: str
    created_at: str
    ttl_seconds: int
    source: str
    provenance: str
    is_valid: bool
    faq_id: str | None


class CacheStore:
    """Persist entries in SQLite and retrieve normalised embeddings by cosine score."""
    def __init__(self, database_path: str = ":memory:") -> None:
        self.connection = sqlite3.connect(database_path)
        self.connection.row_factory = sqlite3.Row
        self.index = None
        self.entry_ids: list[int] = []
        self.connection.execute("""CREATE TABLE IF NOT EXISTS cache_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT, query TEXT NOT NULL, answer TEXT NOT NULL,
            tenant TEXT NOT NULL, policy_version TEXT NOT NULL, created_at TEXT NOT NULL,
            ttl_seconds INTEGER NOT NULL, source TEXT NOT NULL, provenance TEXT NOT NULL,
            is_valid INTEGER NOT NULL DEFAULT 1, faq_id TEXT, embedding BLOB NOT NULL, dimensions INTEGER NOT NULL)""")
        self.connection.commit()

    def add(self, query: str, answer: str, tenant: str, policy_version: str, embedding: np.ndarray,
            ttl_seconds: int = 86400, source: str = "llm", provenance: str = "faq", faq_id: str | None = None) -> CacheEntry:
        """Insert a cache entry and add its vector to the search index."""
        vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
        cursor = self.connection.execute(
            "INSERT INTO cache_entries(query,answer,tenant,policy_version,created_at,ttl_seconds,source,provenance,is_valid,faq_id,embedding,dimensions) VALUES(?,?,?,?,?,?,?,?,1,?,?,?)",
            (query, answer, tenant, policy_version, datetime.now(timezone.utc).isoformat(), ttl_seconds, source, provenance, faq_id, vector.tobytes(), vector.size),
        )
        self.connection.commit()
        entry = self.get(cursor.lastrowid)
        assert entry is not None
        self._append(entry.id, vector)
        return entry

    def get(self, entry_id: int) -> CacheEntry | None:
        """Get a single entry by id."""
        row = self.connection.execute("SELECT * FROM cache_entries WHERE id=?", (entry_id,)).fetchone()
        return self._entry(row) if row else None

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self.connection.close()

    def entries(self) -> list[CacheEntry]:
        """Return all persisted entries, including invalidated entries."""
        rows = self.connection.execute("SELECT * FROM cache_entries ORDER BY id").fetchall()
        return [self._entry(row) for row in rows]

    def search(self, vector: np.ndarray, top_k: int = 1) -> list[tuple[CacheEntry, float]]:
        """Return the nearest valid vectors with their cosine similarities."""
        if self.index is None:
            return []
        query = np.ascontiguousarray(np.asarray(vector, dtype=np.float32).reshape(1, -1))
        if faiss is not None:
            scores, positions = self.index.search(query, len(self.entry_ids))
            pairs = [(self.entry_ids[p], float(score)) for score, p in zip(scores[0], positions[0]) if p >= 0]
        else:
            scores = self.index @ query[0]
            positions = np.arange(len(self.entry_ids))
            pairs = [(self.entry_ids[int(p)], float(scores[int(p)])) for p in positions]
        pairs.sort(key=lambda pair: (-pair[1], pair[0]))
        return [(entry, score) for entry_id, score in pairs[:top_k] if (entry := self.get(entry_id))]

    def invalidate(self, tenant: str, policy_version: str | None = None) -> int:
        """Mark a tenant's entries invalid and rebuild its vector index."""
        statement, params = "UPDATE cache_entries SET is_valid=0 WHERE tenant=?", [tenant]
        if policy_version is not None:
            statement += " AND policy_version=?"
            params.append(policy_version)
        cursor = self.connection.execute(statement, params)
        self.connection.commit()
        self.rebuild_index()
        return cursor.rowcount

    def invalidate_except_policy(self, tenant: str, policy_version: str) -> int:
        """Invalidate stale entries for a tenant while retaining its active version."""
        cursor = self.connection.execute(
            "UPDATE cache_entries SET is_valid=0 WHERE tenant=? AND policy_version<>?", (tenant, policy_version)
        )
        self.connection.commit()
        self.rebuild_index()
        return cursor.rowcount

    def rebuild_index(self) -> None:
        """Build the vector index from valid records in SQLite."""
        rows = self.connection.execute("SELECT id,embedding,dimensions FROM cache_entries WHERE is_valid=1 ORDER BY id").fetchall()
        self.entry_ids = [row["id"] for row in rows]
        if not rows:
            self.index = None
            return
        vectors = np.ascontiguousarray(np.vstack([np.frombuffer(row["embedding"], dtype=np.float32, count=row["dimensions"]) for row in rows]))
        if faiss is None:
            self.index = vectors
        else:
            self.index = faiss.IndexFlatIP(vectors.shape[1])
            self.index.add(vectors)

    def _append(self, entry_id: int, vector: np.ndarray) -> None:
        if self.index is None:
            self.entry_ids = [entry_id]
            if faiss is None:
                self.index = np.ascontiguousarray(vector.reshape(1, -1))
            else:
                self.index = faiss.IndexFlatIP(vector.size)
                self.index.add(np.ascontiguousarray(vector.reshape(1, -1)))
            return
        if faiss is None:
            self.index = np.vstack((self.index, vector))
        else:
            self.index.add(np.ascontiguousarray(vector.reshape(1, -1)))
        self.entry_ids.append(entry_id)

    @staticmethod
    def _entry(row: sqlite3.Row) -> CacheEntry:
        return CacheEntry(row["id"], row["query"], row["answer"], row["tenant"], row["policy_version"], row["created_at"], row["ttl_seconds"], row["source"], row["provenance"], bool(row["is_valid"]), row["faq_id"])
