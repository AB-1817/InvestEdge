"""
FastAPI Routes for InvestEdge Vector RAG (/api/v2/rag).
"""
import logging
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from auth import AuthUser, admin_user
from jobs import enqueue
from symbols import Symbol

from .retriever import Citation, Retriever

logger = logging.getLogger("investedge.rag.routes")
router = APIRouter(prefix="/api/v2/rag", tags=["Vector RAG v2"])

retriever_instance = Retriever()


class RAGQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000, description="User search query")
    symbol: Optional[Symbol] = Field(default=None, description="Optional stock symbol to filter by (e.g. RELIANCE)")
    k: int = Field(default=4, ge=1, le=15, description="Number of document chunks to retrieve")
    use_mmr: bool = Field(default=True, description="Enable Maximal Marginal Relevance diversity reranking")


class RAGQueryResponse(BaseModel):
    query: str
    symbol: Optional[str] = None
    status: str
    answer: Optional[str] = None
    refusal_reason: Optional[str] = None
    citations: List[Citation]
    retrieved_count: int
    disclaimer: str
    source: str
    as_of: str


class RAGIngestRequest(BaseModel):
    symbols: Optional[List[str]] = Field(default=None, max_length=50, description="List of symbols to ingest (defaults to top NSE symbols)")


@router.post("/query", response_model=RAGQueryResponse)
async def query_rag_endpoint(req: RAGQueryRequest) -> Any:
    """
    Semantic similarity search and generative Q&A over financial documents with citations.
    """
    result = await retriever_instance.answer_with_rag(query=req.query, symbol=req.symbol, k=req.k)
    return RAGQueryResponse(
        query=req.query, symbol=req.symbol, status=result.status, answer=result.answer,
        refusal_reason=result.refusal_reason, citations=result.citations,
        retrieved_count=len(result.citations), disclaimer=result.disclaimer, source=result.source, as_of=result.as_of,
    )


@router.post("/ingest")
async def ingest_documents_endpoint(
    req: Optional[RAGIngestRequest] = None,
    admin: AuthUser = Depends(admin_user)
) -> Any:
    """
    Ingestion endpoint for populating the pgvector store (runs on the worker).
    Admin only (Supabase app_metadata.role == "admin").
    """
    symbols = req.symbols if req else None
    try:
        return await enqueue("ingest_rag", symbols)
    except Exception as e:
        logger.error(f"Error running document ingestion: {e}")
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {e!s}") from None
