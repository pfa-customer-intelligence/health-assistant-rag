"""Route de recherche et accès partagé au moteur de passages."""

import os
from typing import Annotated

from chromadb.errors import ChromaError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from ai_service.indexing.embedder import EmbeddingError, get_embedder
from ai_service.indexing.store import EmbeddingModelMismatch, PassageStore
from ai_service.ollama import validate_local_endpoint
from ai_service.search import DEFAULT_LIMIT, MAX_LIMIT, SearchResult, search_passages
from backend.auth.dependencies import require_user

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class SearchRequest(BaseModel):
    question: Question
    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT


def retrieve(question: str, limit: int = DEFAULT_LIMIT) -> SearchResult:
    base_url = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
    if os.getenv("EMBEDDING_MODEL") != "hash":
        try:
            validate_local_endpoint(base_url)
        except ValueError as exc:
            raise HTTPException(503, detail={
                "code": "embedding_configuration",
                "message": "Configurer une URL Ollama locale pour les embeddings.",
            }) from exc

    try:
        embedder = get_embedder()
        directory = os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma"
        return search_passages(question, limit, PassageStore(directory, embedder.name), embedder)
    except EmbeddingError as exc:
        status = {"embedding_timeout": 504, "embedding_invalid_response": 502}.get(exc.code, 503)
        raise HTTPException(status, detail={
            "code": exc.code, "message": "Impossible de calculer l’embedding de la question.",
        }) from exc
    except (ChromaError, EmbeddingModelMismatch, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={
            "code": "search_index_unavailable", "message": "L’index de recherche est indisponible.",
        }) from exc


@router.post("/search")
def search(request: SearchRequest) -> SearchResult:
    return retrieve(request.question, request.limit)
