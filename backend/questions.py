"""Routes T13 : questions sourcées et historique personnel."""

from dataclasses import replace
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ai_service.ollama import OllamaDiagnosticError
from backend.auth.accounts import Account
from backend.auth.dependencies import require_user
from backend.chat import ChatAnswer, ChatCitation, ask, history_entries, model_error, save_answer_trace
from backend.documents.catalog import documents_for_versions
from backend.search import Question, get_search_session
from backend.safety import enforce_documentary_question
from business.safety import redact_identifiers

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])


class QuestionRequest(BaseModel):
    question: Question


class CitationDTO(BaseModel):
    number: int
    passage_id: str
    document_id: UUID
    version_id: UUID
    reference: str
    title: str
    source: str
    source_url: str
    page_start: int
    page_end: int
    excerpt: str
    pdf_url: str


class QuestionDTO(BaseModel):
    status: Literal["answered", "clarification_required", "insufficient_evidence"]
    answer: str | None
    message: str | None
    citations: list[CitationDTO]
    prompt_version: str
    disclaimer: str
    interaction_id: UUID | None


class HistoryCitationDTO(BaseModel):
    id: UUID
    document_version_id: UUID
    page: int
    excerpt: str
    rank: int
    document_id: UUID | None = None
    title: str | None = None
    source: str | None = None
    source_url: str | None = None
    pdf_url: str


class HistoryEntryDTO(BaseModel):
    id: UUID
    question: str
    answer: str
    created_at: datetime
    citations: list[HistoryCitationDTO]


def _citation_dto(citation: ChatCitation) -> CitationDTO:
    reference = citation.reference
    return CitationDTO(
        number=citation.number, passage_id=citation.passage_id,
        document_id=reference.document_id, version_id=reference.version_id,
        reference=reference.reference, title=reference.title,
        source=reference.source, source_url=reference.source_url,
        page_start=reference.page_start, page_end=reference.page_end,
        excerpt=citation.excerpt,
        pdf_url=f"/api/v1/documents/versions/{reference.version_id}/pdf",
    )


@router.post("/questions")
def ask_question(
    request: QuestionRequest,
    account: Annotated[Account, Depends(require_user)],
    search_session: Annotated[Session, Depends(get_search_session)],
) -> QuestionDTO:
    """Réponse sourcée T08 avec références consultables ; erreurs amont explicites."""
    enforce_documentary_question(request.question)
    try:
        result = ask(request.question, search_session=search_session)
    except OllamaDiagnosticError as exc:
        status, detail = model_error(exc)
        raise HTTPException(status, detail=detail) from exc
    if result.status == "answered":
        try:
            interaction_id = save_answer_trace(search_session, account=account, result=result)
        except (SQLAlchemyError, ValueError) as exc:
            search_session.rollback()
            raise HTTPException(503, detail={
                "code": "history_unavailable",
                "message": "L’historique est indisponible. La réponse n’a pas été enregistrée.",
            }) from exc
        result = replace(result, interaction_id=interaction_id)
    return _question_dto(result)


def _question_dto(result: ChatAnswer) -> QuestionDTO:
    return QuestionDTO(
        status=result.status, answer=result.answer, message=result.message,
        citations=[_citation_dto(c) for c in result.citations],
        prompt_version=result.prompt_version, disclaimer=result.disclaimer,
        interaction_id=result.interaction_id,
    )


@router.get("/history")
def read_history_route(
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_search_session)],
) -> list[HistoryEntryDTO]:
    """Historique personnel, du plus récent au plus ancien, citations par rang."""
    entries = []
    history = history_entries(session, account=account)
    documents = documents_for_versions(session, list({
        citation.document_version_id
        for entry in history for citation in entry["citations"]
    }))
    for entry in history:
        citations = [
            HistoryCitationDTO(
                id=citation.id,
                document_version_id=citation.document_version_id,
                page=citation.page, excerpt=redact_identifiers(citation.excerpt), rank=citation.rank,
                document_id=document.document_id if document else None,
                title=document.title if document else None,
                source=document.source if document else None,
                source_url=document.source_url if document else None,
                pdf_url=(
                    f"/api/v1/documents/versions/{citation.document_version_id}/pdf"
                ),
            )
            for citation in entry["citations"]
            for document in (documents.get(citation.document_version_id),)
        ]
        entries.append(HistoryEntryDTO(
            id=entry["id"], question=redact_identifiers(entry["question"]),
            answer=redact_identifiers(entry["answer"]),
            created_at=entry["created_at"], citations=citations,
        ))
    return entries
