"""Tests deliberately use the deterministic offline embedder."""
import os

os.environ.setdefault("CACHEGUARD_EMBEDDER", "fallback")
