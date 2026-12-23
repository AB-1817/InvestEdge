"""
InvestEdge RAG (Retrieval-Augmented Generation) package.
Provides modular vector embeddings, pgvector store, unstructured/structured ingestion,
and semantic retriever with citations.
"""
from .embeddings import BaseEmbeddingProvider, get_embedding_provider
from .ingest import chunk_text, run_full_ingestion
from .retriever import Citation, Retriever
from .store import Document, PgVectorStore, SearchResult

__all__ = [
    "BaseEmbeddingProvider",
    "Citation",
    "Document",
    "PgVectorStore",
    "Retriever",
    "SearchResult",
    "chunk_text",
    "get_embedding_provider",
    "run_full_ingestion",
]
