"""Parcours T14 : analyse d'une version documentaire validée."""

import os
from typing import Annotated
from uuid import UUID

from chromadb.errors import ChromaError
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ai_service.document_classification import DocumentClassification, classify_document
from ai_service.document_summary import DocumentSummary, summarize_document
from ai_service.indexing.embedder import get_embedder
from ai_service.indexing.store import PassageStore
from ai_service.ollama import MODEL_ERRORS, OllamaDiagnosticError
from backend.answer_cache import cached
from backend.auth.dependencies import require_user
from backend.db.models import DocumentVersion
from backend.search import get_search_session

router = APIRouter(prefix="/api/v1")


class DocumentRequest(BaseModel):
    version_id: UUID


class SummaryRequest(DocumentRequest):
    first_page: Annotated[int, Field(strict=True, ge=1)] | None = None
    last_page: Annotated[int, Field(strict=True, ge=1)] | None = None

    @model_validator(mode="after")
    def valid_range(self):
        if self.first_page and self.last_page and self.first_page > self.last_page:
            raise ValueError("La première page doit précéder la dernière.")
        return self


def validated_version(session: Session, version_id: UUID) -> DocumentVersion:
    try:
        version = session.get(DocumentVersion, version_id, populate_existing=True)
    except SQLAlchemyError as exc:
        raise HTTPException(503, detail={"code": "document_state_unavailable",
            "message": "L’état documentaire est indisponible."}) from exc
    if version is None or version.status != "validated":
        raise HTTPException(404, detail={"code": "version_not_found",
            "message": "Version validée introuvable."})
    return version


def analyze(session: Session, request: DocumentRequest):
    version = validated_version(session, request.version_id)
    if isinstance(request, SummaryRequest):
        if any(page and page > version.page_count for page in (request.first_page, request.last_page)):
            raise HTTPException(422, detail={"code": "invalid_page_range",
                "message": "La plage dépasse le nombre de pages du document."})
    pages = (request.first_page, request.last_page) if isinstance(request, SummaryRequest) else ()
    result = cached(session, (type(request).__name__, request.version_id, *pages),
                    lambda: _analyze(session, request))
    validated_version(session, request.version_id)
    return result


def _analyze(session: Session, request: DocumentRequest):
    session.rollback()
    try:
        store = PassageStore(os.getenv("CHROMA_PERSIST_DIRECTORY") or "./data/chroma", get_embedder().name)
        if isinstance(request, SummaryRequest):
            return summarize_document(store, request.version_id, request.first_page, request.last_page)
        else:
            return classify_document(store, request.version_id)
    except OllamaDiagnosticError as exc:
        status, message = MODEL_ERRORS[exc.code]
        raise HTTPException(status, detail={"code": exc.code, "message": message}) from exc
    except (ChromaError, OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, detail={"code": "search_index_unavailable",
            "message": "L’index documentaire est indisponible."}) from exc


@router.post("/summarize")
def summarize(request: SummaryRequest, account: Annotated[object, Depends(require_user)],
              session: Annotated[Session, Depends(get_search_session)]) -> DocumentSummary:
    return analyze(session, request)


@router.post("/classify")
def classify(request: DocumentRequest, account: Annotated[object, Depends(require_user)],
             session: Annotated[Session, Depends(get_search_session)]) -> DocumentClassification:
    return analyze(session, request)
