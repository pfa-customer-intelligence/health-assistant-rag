"""Adaptation HTTP des règles métier T15."""

from fastapi import HTTPException

from business.safety import question_restriction


def enforce_documentary_question(question: str) -> None:
    restriction = question_restriction(question)
    if restriction:
        code, message = restriction
        raise HTTPException(422, detail={"code": code, "message": message})
