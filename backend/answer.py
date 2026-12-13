"""Point d'entrée local du service de question-réponse sourcée."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ai_service.ollama import MODEL_ERRORS, OllamaDiagnosticError
from ai_service.rag import AnswerResult, answer_question
from backend.search import Question, retrieve

router = APIRouter(prefix="/api/v1")


class AnswerRequest(BaseModel):
    question: Question


@router.post("/answer")
def answer(request: AnswerRequest) -> AnswerResult:
    passages = retrieve(request.question)
    try:
        return answer_question(request.question, passages)
    except OllamaDiagnosticError as exc:
        status, message = MODEL_ERRORS[exc.code]
        raise HTTPException(status, detail={"code": exc.code, "message": message}) from exc
