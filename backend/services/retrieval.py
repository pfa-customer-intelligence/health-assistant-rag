"""Recherche de passages limitée aux versions validées."""

import os
from dataclasses import replace

from chromadb.errors import ChromaError
from sqlalchemy.orm import Session

from ai_service.indexing.embedder import EmbeddingError, get_embedder
from ai_service.indexing.store import EmbeddingModelMismatch, PassageStore
from ai_service.ollama import validate_local_endpoint
from ai_service.search import DEFAULT_LIMIT, SearchResult, search_passages
from backend.services.eligibility import EligibilityUnavailable, eligible_version_ids
from backend.services.errors import ServiceError
from backend.services.safety import enforce_documentary_question
from business.safety import redact_identifiers


def retrieve(
    question: str, limit: int = DEFAULT_LIMIT, *, session: Session,
) -> SearchResult:
    base_url = os.getenv("OLLAMA_BASE_URL") or "http://localhost:11434"
    if os.getenv("EMBEDDING_MODEL") != "hash":
        try:
            validate_local_endpoint(base_url)
        except ValueError as exc:
            raise ServiceError(
                "unavailable", "embedding_configuration",
                "Configurer une URL Ollama locale pour les embeddings.",
            ) from exc

    try:
        embedder = get_embedder()
        directory = os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma"
        return search_passages(
            question, limit, PassageStore(directory, embedder.name), embedder,
            eligible_versions=lambda ids: eligible_version_ids(session, ids),
        )
    except EligibilityUnavailable as exc:
        raise ServiceError(
            "unavailable", "document_state_unavailable",
            "L’état documentaire est indisponible ; la recherche est suspendue.",
        ) from exc
    except EmbeddingError as exc:
        kind = {
            "embedding_timeout": "timeout", "embedding_invalid_response": "bad_response",
        }.get(exc.code, "unavailable")
        raise ServiceError(kind, exc.code, "Impossible de calculer l’embedding de la question.") from exc
    except (ChromaError, EmbeddingModelMismatch, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise ServiceError(
            "unavailable", "search_index_unavailable", "L’index de recherche est indisponible.",
        ) from exc


def retrieve_eligible(
    question: str, limit: int = DEFAULT_LIMIT, *, session: Session,
) -> SearchResult:
    """Recherche limitée aux versions validées avant classement et plafonnement."""
    return retrieve(question, limit, session=session)


def search_documents(question: str, limit: int, *, session: Session) -> SearchResult:
    """Recherche demandée par un utilisateur : garde-fous avant, masquage après."""
    enforce_documentary_question(question)
    result = retrieve_eligible(question, limit, session=session)
    return replace(result, passages=[
        replace(hit, text=redact_identifiers(hit.text)) for hit in result.passages
    ])
