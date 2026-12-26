"""Contrôleur T08/T13 : questions sourcées et historique personnel."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ai_service.rag import AnswerResult
from backend.auth.accounts import Account
from backend.controllers.access import require_user
from backend.controllers.sessions import get_search_session
from backend.services import chat
from backend.views.questions import (
    AnswerRequest, HistoryEntryDTO, QuestionDTO, QuestionRequest, history_view, question_view,
)

answer_router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])
router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])


@answer_router.post("/answer")
def answer(
    request: AnswerRequest,
    session: Annotated[Session, Depends(get_search_session)],
) -> AnswerResult:
    return chat.answer_without_trace(request.question, session=session)


@router.post("/questions")
def ask_question(
    request: QuestionRequest,
    account: Annotated[Account, Depends(require_user)],
    search_session: Annotated[Session, Depends(get_search_session)],
) -> QuestionDTO:
    """Réponse sourcée T08 avec références consultables ; erreurs amont explicites."""
    return question_view(chat.answer_question_for(
        request.question, account=account, session=search_session,
    ))


@router.get("/history")
def read_history_route(
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_search_session)],
) -> list[HistoryEntryDTO]:
    """Historique personnel, du plus récent au plus ancien, citations par rang."""
    return history_view(*chat.personal_history(session, account=account))
