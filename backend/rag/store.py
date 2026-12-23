"""
Vector store interface and the pgvector implementation for InvestEdge RAG.

RAG runs in worker threads (sync callers), so this store uses a synchronous SQLAlchemy engine on the same
DATABASE_URL as the async app engine.
"""
import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any, Dict, List, NoReturn, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from db.models import EMBED_DIM
from db.session import is_postgres, sync_database_url

logger = logging.getLogger("investedge.rag.store")


class Document(BaseModel):
    """Represents a chunked document to be embedded and indexed."""
    id: str = Field(..., description="Unique document chunk identifier")
    text: str = Field(..., description="Raw text snippet")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata dictionary")


class SearchResult(BaseModel):
    """Result returned from similarity search."""
    id: str
    text: str
    metadata: Dict[str, Any]
    score: float = Field(..., description="Similarity score or distance (higher is better)")


class BaseVectorStore(ABC):
    """Abstract interface for vector database implementations."""

    @abstractmethod
    def add_documents(self, documents: List[Document], embeddings: List[List[float]]) -> List[str]:
        """Index a batch of documents with their corresponding precomputed embeddings."""
        pass

    @abstractmethod
    def similarity_search(
        self,
        query_embedding: List[float],
        k: int = 5,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """Perform similarity search with optional metadata filters."""
        pass

    @abstractmethod
    def count(self) -> int:
        """Returns the total number of documents indexed."""
        pass

    @abstractmethod
    def clear(self) -> None:
        """Clears the collection."""
        pass


COLUMN_FIELDS = ("symbol", "doc_type", "source", "title", "url", "published_at")


class VectorStoreUnavailable(HTTPException):
    def __init__(self, reason: str):
        super().__init__(503, f"Vector search unavailable: {reason}")


def _vec(v: List[float]) -> str:
    return "[" + ",".join(f"{float(x):.7g}" for x in v) + "]"


def _parse_ts(v: Any) -> Optional[datetime]:
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v))
    except ValueError:
        return None


class PgVectorStore(BaseVectorStore):
    """Cosine-distance search over public.rag_chunks (pgvector, HNSW index created by the migration)."""

    def __init__(self, engine: Any=None) -> None:
        if engine is None:
            if not is_postgres():
                raise VectorStoreUnavailable("RAG needs Postgres with pgvector; set DATABASE_URL")
            engine = create_engine(sync_database_url(), pool_pre_ping=True)
        self._engine = engine

    def _guard(self, e: DBAPIError) -> NoReturn:
        logger.error("pgvector error: %s", e.orig)
        raise VectorStoreUnavailable("database error (is the schema migrated and pgvector installed?)") from e

    def add_documents(self, documents: List[Document], embeddings: List[List[float]]) -> List[str]:
        if not documents:
            return []
        if len(documents) != len(embeddings):
            raise ValueError("documents and embeddings differ in length")
        for e in embeddings:
            if len(e) != EMBED_DIM:
                raise ValueError(f"embedding has {len(e)} dimensions; the store is fixed at {EMBED_DIM}")
        rows = []
        for d, e in zip(documents, embeddings, strict=True):
            m = dict(d.metadata)
            extra = {k: v for k, v in m.items() if k not in COLUMN_FIELDS and v is not None}
            rows.append({"id": d.id, "symbol": m.get("symbol"), "doc_type": m.get("doc_type"), "source": m.get("source"),
                         "title": m.get("title"), "url": m.get("url") or None, "published_at": _parse_ts(m.get("published_at")),
                         "text": d.text, "extra": json.dumps(extra, default=str), "emb": _vec(e)})
        try:
            with self._engine.begin() as c:
                c.execute(text("""
                    INSERT INTO rag_chunks (id, symbol, doc_type, source, title, url, published_at, text, extra, embedding)
                    VALUES (:id, :symbol, :doc_type, :source, :title, :url, :published_at, :text,
                            CAST(:extra AS jsonb), CAST(:emb AS vector))
                    ON CONFLICT (id) DO UPDATE SET symbol = EXCLUDED.symbol, doc_type = EXCLUDED.doc_type,
                        source = EXCLUDED.source, title = EXCLUDED.title, url = EXCLUDED.url,
                        published_at = EXCLUDED.published_at, text = EXCLUDED.text, extra = EXCLUDED.extra,
                        embedding = EXCLUDED.embedding"""), rows)
        except DBAPIError as e:
            self._guard(e)
        return [d.id for d in documents]

    def similarity_search(self, query_embedding: List[float], k: int = 5,
                          filters: Optional[Dict[str, Any]] = None) -> List[SearchResult]:
        if len(query_embedding) != EMBED_DIM:
            raise ValueError(f"query embedding has {len(query_embedding)} dimensions; expected {EMBED_DIM}")
        where, params = [], {"q": _vec(query_embedding), "k": int(k)}
        for i, (key, val) in enumerate((filters or {}).items()):
            if val is None:
                continue
            if key in COLUMN_FIELDS and key != "published_at":
                where.append(f"{key} = :f{i}")
            else:
                where.append(f"extra ->> :k{i} = :f{i}")
                params[f"k{i}"] = key
            params[f"f{i}"] = str(val)
        sql = ("SELECT id, text, symbol, doc_type, source, title, url, published_at, extra, "  # noqa: S608 - only allow-listed column names are interpolated; values are bound
               "1 - (embedding <=> CAST(:q AS vector)) AS score FROM rag_chunks "
               + ("WHERE " + " AND ".join(where) + " " if where else "")
               + "ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k")
        try:
            with self._engine.connect() as c:
                rows = c.execute(text(sql), params).mappings().all()
        except DBAPIError as e:
            self._guard(e)
        out = []
        for r in rows:
            meta = {k: r[k] for k in COLUMN_FIELDS if r[k] is not None}
            if meta.get("published_at"):
                meta["published_at"] = meta["published_at"].isoformat()
            meta.update(r["extra"] or {})
            meta["chunk_id"] = r["id"]
            out.append(SearchResult(id=r["id"], text=r["text"], metadata=meta, score=round(float(r["score"]), 4)))
        return out

    def count(self) -> int:
        try:
            with self._engine.connect() as c:
                return int(c.execute(text("SELECT count(*) FROM rag_chunks")).scalar_one())
        except DBAPIError as e:
            self._guard(e)

    def clear(self) -> None:
        try:
            with self._engine.begin() as c:
                c.execute(text("DELETE FROM rag_chunks"))
        except DBAPIError as e:
            self._guard(e)
