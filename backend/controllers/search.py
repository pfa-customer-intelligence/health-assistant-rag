"""Contrôleur de la recherche de passages."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ai_service.search import SearchResult
from backend.controllers.access import require_user
from backend.controllers.sessions import get_search_session
from backend.services import retrieval
from backend.views.questions import SearchRequest

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])


@router.post("/search")
def search(
    request: SearchRequest,
    account: Annotated[object, Depends(require_user)],
    session: Annotated[Session, Depends(get_search_session)],
) -> SearchResult:
    """Recherche authentifiée limitée aux versions validées dans PostgreSQL."""
    return retrieval.search_documents(request.question, request.limit, session=session)
