"""TEST-ONLY embedding provider: deterministic hashed bag-of-words/n-grams, no model download.

Not semantic. It exists so tests can exercise pgvector without a network. It must never be
imported by application code (a test asserts this).
"""
import hashlib
import math
from typing import List

from rag.embeddings import BaseEmbeddingProvider


class HashEmbeddingProvider(BaseEmbeddingProvider):
    """
    Deterministic offline embedding provider using character n-gram hashing and L2 normalization.
    Guarantees deterministic vector representations for offline testing and fallback without external APIs.
    """

    def __init__(self, dim: int = 384):
        self._dim = dim

    @property
    def dimension(self) -> int:
        return self._dim

    def _embed_single(self, text: str) -> List[float]:
        if not text:
            return [0.0] * self._dim

        vec = [0.0] * self._dim
        words = text.lower().split()
        for i, word in enumerate(words):
            # Generate deterministic index and magnitude using MD5
            digest = hashlib.md5(f"{word}_{i % 7}".encode(), usedforsecurity=False).hexdigest()
            idx = int(digest[:6], 16) % self._dim
            val = ((int(digest[6:10], 16) / 0xFFFF) * 2.0) - 1.0
            vec[idx] += val

        # Add n-gram hash features
        for k in range(len(text) - 3):
            sub = text[k:k+4].lower()
            digest = hashlib.sha256(sub.encode("utf-8")).hexdigest()
            idx = int(digest[:6], 16) % self._dim
            vec[idx] += 0.5

        # L2 normalize
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 1e-9:
            return [round(v / norm, 6) for v in vec]
        return [0.0] * self._dim

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        return [self._embed_single(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._embed_single(text)
