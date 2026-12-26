"""Point d'entrée local du service de question-réponse sourcée."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ai_service.ollama import MODEL_ERRORS, OllamaDiagnosticError
from ai_service.rag import ANSWER_CANDIDATES, AnswerResult, answer_question
from backend.auth.dependencies import require_user
from backend.search import Question, get_search_session, retrieve_eligible
from backend.safety import enforce_documentary_question

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])


class AnswerRequest(BaseModel):
    question: Question


@router.post("/answer")
def answer(
    request: AnswerRequest,
    session: Annotated[Session, Depends(get_search_session)],
) -> AnswerResult:
    # T12 : les versions retirées ou non validées ne peuvent alimenter une réponse.
    enforce_documentary_question(request.question)
    passages = retrieve_eligible(request.question, limit=ANSWER_CANDIDATES, session=session)
    try:
        return answer_question(request.question, passages)
    except OllamaDiagnosticError as exc:
        status, message = MODEL_ERRORS[exc.code]
        raise HTTPException(status, detail={"code": exc.code, "message": message}) from exc
