"""Embedding providers for RAG.

The vector store is fixed at EMBED_DIM (384) dimensions, so the one real provider is a local
ONNX model (fastembed, BAAI/bge-small-en-v1.5). There is no hash/fake fallback: if the model
cannot be loaded, EmbeddingUnavailable (HTTP 503) is raised and callers report it. Tests inject
their own provider with set_embedding_provider().
"""
import logging
import threading
from abc import ABC, abstractmethod
from typing import List, Optional

from fastapi import HTTPException

logger = logging.getLogger("investedge.rag.embeddings")

EMBED_DIM = 384
DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class EmbeddingUnavailable(HTTPException):
    def __init__(self, reason: str) -> None:
        super().__init__(status_code=503, detail={
            "status": "unavailable", "source": "embedding model", "reason": reason})


class BaseEmbeddingProvider(ABC):
    @property
    @abstractmethod
    def dimension(self) -> int: ...

    @abstractmethod
    def embed_documents(self, texts: List[str]) -> List[List[float]]: ...

    @abstractmethod
    def embed_query(self, text: str) -> List[float]: ...


class FastEmbedProvider(BaseEmbeddingProvider):
    """Local ONNX embeddings. The model is downloaded once into the cache dir (bake it into the image)."""

    def __init__(self, model_name: str = DEFAULT_MODEL, cache_dir: Optional[str] = None):
        self.model_name = model_name
        try:
            from fastembed import TextEmbedding
            self._model = TextEmbedding(model_name=model_name, cache_dir=cache_dir)
        except Exception as e:
            raise EmbeddingUnavailable(f"could not load {model_name}: {type(e).__name__}: {e}") from e

    @property
    def dimension(self) -> int:
        return EMBED_DIM

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        return [v.tolist() for v in self._model.embed(texts)]

    def embed_query(self, text: str) -> List[float]:
        return [float(x) for x in next(iter(self._model.query_embed(text)))]


_provider: Optional[BaseEmbeddingProvider] = None
_lock = threading.Lock()


def get_embedding_provider() -> BaseEmbeddingProvider:
    """Process-wide provider, loaded on first use (or at startup in production)."""
    global _provider
    if _provider is None:
        with _lock:
            if _provider is None:
                from config import get_settings
                s = get_settings()
                _provider = FastEmbedProvider(s.embedding_model, s.embedding_cache_dir)
                logger.info("Embedding model loaded: %s (%d dims)", s.embedding_model, _provider.dimension)
    return _provider


def set_embedding_provider(provider: Optional[BaseEmbeddingProvider]) -> None:
    global _provider
    _provider = provider
