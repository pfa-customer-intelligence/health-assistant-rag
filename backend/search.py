"""Route de recherche et accès partagé au moteur de passages."""

import os
from collections.abc import Iterator
from typing import Annotated

from chromadb.errors import ChromaError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from ai_service.indexing.embedder import EmbeddingError, get_embedder
from ai_service.indexing.store import EmbeddingModelMismatch, PassageStore
from ai_service.ollama import validate_local_endpoint
from ai_service.search import DEFAULT_LIMIT, MAX_LIMIT, SearchResult, search_passages
from backend.auth.dependencies import require_user
from backend.documents.eligibility import EligibilityUnavailable, eligible_version_ids
from backend.safety import enforce_documentary_question
from business.safety import redact_identifiers
from dataclasses import replace

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class SearchRequest(BaseModel):
    question: Question
    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT


def get_search_session() -> Iterator[Session]:
    """Session de vérification d'éligibilité, remplaçable dans les tests."""
    from backend.db.session import make_session_factory

    session = make_session_factory()()
    try:
        yield session
    finally:
        session.close()


def retrieve(
    question: str, limit: int = DEFAULT_LIMIT, *, session: Session,
) -> SearchResult:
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
        return search_passages(
            question, limit, PassageStore(directory, embedder.name), embedder,
            eligible_versions=lambda ids: eligible_version_ids(session, ids),
        )
    except EligibilityUnavailable as exc:
        raise HTTPException(503, detail={
            "code": "document_state_unavailable",
            "message": "L’état documentaire est indisponible ; la recherche est suspendue.",
        }) from exc
    except EmbeddingError as exc:
        status = {"embedding_timeout": 504, "embedding_invalid_response": 502}.get(exc.code, 503)
        raise HTTPException(status, detail={
            "code": exc.code, "message": "Impossible de calculer l’embedding de la question.",
        }) from exc
    except (ChromaError, EmbeddingModelMismatch, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={
            "code": "search_index_unavailable", "message": "L’index de recherche est indisponible.",
        }) from exc


def retrieve_eligible(
    question: str, limit: int = DEFAULT_LIMIT, *, session: Session,
) -> SearchResult:
    """Recherche limitée aux versions validées avant classement et plafonnement."""
    return retrieve(question, limit, session=session)


@router.post("/search")
def search(
    request: SearchRequest,
    account: Annotated[object, Depends(require_user)],
    session: Annotated[Session, Depends(get_search_session)],
) -> SearchResult:
    """Recherche authentifiée limitée aux versions validées dans PostgreSQL."""
    enforce_documentary_question(request.question)
    result = retrieve_eligible(request.question, request.limit, session=session)
    return replace(result, passages=[replace(hit, text=redact_identifiers(hit.text)) for hit in result.passages])
