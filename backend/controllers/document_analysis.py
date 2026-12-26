"""Contrôleur T14 : résumé et classification d'une version validée."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ai_service.document_classification import DocumentClassification
from ai_service.document_summary import DocumentSummary
from backend.controllers.access import require_user
from backend.controllers.sessions import get_search_session
from backend.services import document_analysis
from backend.views.document_analysis import DocumentRequest, SummaryRequest

router = APIRouter(prefix="/api/v1")


@router.post("/summarize")
def summarize(request: SummaryRequest, account: Annotated[object, Depends(require_user)],
              session: Annotated[Session, Depends(get_search_session)]) -> DocumentSummary:
    return document_analysis.summarize(
        session, request.version_id, request.first_page, request.last_page,
    )


@router.post("/classify")
def classify(request: DocumentRequest, account: Annotated[object, Depends(require_user)],
             session: Annotated[Session, Depends(get_search_session)]) -> DocumentClassification:
    return document_analysis.classify(session, request.version_id)
