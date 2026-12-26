"""Vue T13 : forme des questions, des réponses sourcées et de l'historique."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from ai_service.search import DEFAULT_LIMIT, MAX_LIMIT
from backend.services.catalog import CatalogEntry
from backend.services.chat import ChatAnswer, ChatCitation
from business.safety import redact_identifiers

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class SearchRequest(BaseModel):
    question: Question
    limit: Annotated[int, Field(strict=True, ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT


class AnswerRequest(BaseModel):
    question: Question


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


def citation_view(citation: ChatCitation) -> CitationDTO:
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


def question_view(result: ChatAnswer) -> QuestionDTO:
    return QuestionDTO(
        status=result.status, answer=result.answer, message=result.message,
        citations=[citation_view(c) for c in result.citations],
        prompt_version=result.prompt_version, disclaimer=result.disclaimer,
        interaction_id=result.interaction_id,
    )


def history_view(
    history: list[dict], documents: dict[UUID, CatalogEntry],
) -> list[HistoryEntryDTO]:
    """Historique affiché, chaque citation complétée par son document."""
    entries = []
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
