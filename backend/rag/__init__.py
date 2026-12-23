"""
InvestEdge RAG (Retrieval-Augmented Generation) package.
Provides modular vector embeddings, pgvector store, unstructured/structured ingestion,
and semantic retriever with citations.
"""
from .embeddings import get_embedding_provider, BaseEmbeddingProvider
from .store import PgVectorStore, Document, SearchResult
from .retriever import Retriever, Citation
from .ingest import run_full_ingestion, chunk_text

__all__ = [
    "get_embedding_provider",
    "BaseEmbeddingProvider",
    "PgVectorStore",
    "Document",
    "SearchResult",
    "Retriever",
    "Citation",
    "run_full_ingestion",
    "chunk_text",
]
