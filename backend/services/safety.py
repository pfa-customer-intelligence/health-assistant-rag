"""Application des garde-fous T15 avant toute recherche."""

from backend.services.errors import ServiceError
from business.safety import question_restriction


def enforce_documentary_question(question: str) -> None:
    restriction = question_restriction(question)
    if restriction:
        code, message = restriction
        raise ServiceError("invalid", code, message)
