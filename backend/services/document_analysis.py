"""Service T14 : résumé et classification d'une version documentaire validée."""

import os
from collections.abc import Callable
from typing import Any
from uuid import UUID

from chromadb.errors import ChromaError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ai_service.document_classification import DocumentClassification, classify_document
from ai_service.document_summary import DocumentSummary, summarize_document
from ai_service.indexing.embedder import get_embedder
from ai_service.indexing.store import PassageStore
from ai_service.ollama import OllamaDiagnosticError
from backend.models.tables import DocumentVersion
from backend.services.answer_cache import cached
from backend.services.errors import ServiceError


def validated_version(session: Session, version_id: UUID) -> DocumentVersion:
    try:
        version = session.get(DocumentVersion, version_id, populate_existing=True)
    except SQLAlchemyError as exc:
        raise ServiceError(
            "unavailable", "document_state_unavailable", "L’état documentaire est indisponible.",
        ) from exc
    if version is None or version.status != "validated":
        raise ServiceError("not_found", "version_not_found", "Version validée introuvable.")
    return version


def summarize(
    session: Session, version_id: UUID, first_page: int | None, last_page: int | None,
) -> DocumentSummary:
    version = validated_version(session, version_id)
    if any(page and page > version.page_count for page in (first_page, last_page)):
        raise ServiceError(
            "invalid", "invalid_page_range", "La plage dépasse le nombre de pages du document.",
        )
    return _analyze(
        session, version_id, ("summary", version_id, first_page, last_page),
        lambda store: summarize_document(store, version_id, first_page, last_page),
    )


def classify(session: Session, version_id: UUID) -> DocumentClassification:
    validated_version(session, version_id)
    return _analyze(
        session, version_id, ("classification", version_id),
        lambda store: classify_document(store, version_id),
    )


def _analyze(session: Session, version_id: UUID, key: tuple, run: Callable[[PassageStore], Any]):
    """Résultat gardé en mémoire ou calculé ; le statut est relu avant de le rendre."""
    result = cached(session, key, lambda: _run(session, run))
    validated_version(session, version_id)
    return result


def _run(session: Session, run: Callable[[PassageStore], Any]):
    session.rollback()
    try:
        return run(PassageStore(
            os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma", get_embedder().name,
        ))
    except OllamaDiagnosticError:
        raise
    except (ChromaError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise ServiceError(
            "unavailable", "search_index_unavailable", "L’index documentaire est indisponible.",
        ) from exc
