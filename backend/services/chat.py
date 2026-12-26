"""Orchestration T13 : question, réponse sourcée et historique personnel.

L'historique conserve un résumé fixe et les extraits du corpus validé.
La question libre et la réponse générée restent transitoires.
"""

from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ai_service.rag import ANSWER_CANDIDATES, AnswerResult, answer_question
from ai_service.search import Reference, SearchResult
from backend.auth.accounts import Account
from backend.models.history import CitationInput
from backend.services.answer_cache import cached, question_key
from backend.services.catalog import CatalogEntry, documents_for_versions
from backend.services.errors import ServiceError
from backend.services.history import read_citations, read_history, record_interaction
from backend.services.retrieval import retrieve_eligible
from backend.services.safety import enforce_documentary_question
from business.safety import DISCLAIMER, redact_identifiers


@dataclass(frozen=True)
class ChatCitation:
    number: int
    passage_id: str
    reference: Reference
    excerpt: str


@dataclass(frozen=True)
class ChatAnswer:
    status: str
    answer: str | None
    message: str | None
    citations: list[ChatCitation]
    prompt_version: str
    disclaimer: str
    interaction_id: UUID | None


def _excerpt(text: str, limit: int = 600) -> str:
    cleaned = " ".join(redact_identifiers(text).split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _chat_citations(result: AnswerResult, passages: SearchResult) -> list[ChatCitation]:
    by_passage = {hit.passage_id: hit for hit in passages.passages}
    citations = []
    for citation in result.citations:
        hit = by_passage.get(citation.passage_id)
        citations.append(ChatCitation(
            number=citation.number, passage_id=citation.passage_id,
            reference=citation.reference,
            excerpt=_excerpt(hit.text) if hit is not None else "",
        ))
    return citations


def ask(question: str, *, search_session: Session) -> ChatAnswer:
    """Réponse déjà calculée pour cette question et ce corpus, sinon recherche et génération."""
    return cached(search_session, ("question", question_key(question)),
                  lambda: _ask(question, search_session=search_session))


def _ask(question: str, *, search_session: Session) -> ChatAnswer:
    passages = retrieve_eligible(question, limit=ANSWER_CANDIDATES, session=search_session)
    search_session.rollback()
    result = answer_question(question, passages)

    return ChatAnswer(
        status=result.status, answer=result.answer, message=result.message,
        citations=_chat_citations(result, passages),
        prompt_version=result.prompt_version,
        disclaimer=DISCLAIMER, interaction_id=None,
    )


def save_answer_trace(session: Session, *, account: Account, result: ChatAnswer) -> UUID:
    """Enregistre la provenance d'une réponse sans recopier les textes libres."""
    interaction = record_interaction(
        session,
        account=account,
        question="Question documentaire",
        answer="Réponse sourcée. Les extraits ci-dessous proviennent du corpus validé.",
        citations=tuple(
            CitationInput(
                document_version_id=citation.reference.version_id,
                page=citation.reference.page_start,
                excerpt=citation.excerpt,
                rank=citation.number,
            )
            for citation in result.citations
        ),
    )
    interaction_id = interaction.id
    session.commit()
    return interaction_id


def history_entries(session: Session, *, account: Account) -> list[dict]:
    entries = []
    for interaction in read_history(session, account=account):
        citations = read_citations(session, account=account, interaction_id=interaction.id)
        entries.append({
            "id": interaction.id,
            "question": interaction.question,
            "answer": interaction.answer,
            "created_at": interaction.created_at,
            "citations": citations,
        })
    return entries


def answer_question_for(
    question: str, *, account: Account, session: Session,
) -> ChatAnswer:
    """Parcours complet : garde-fous, réponse sourcée, puis trace si une réponse existe."""
    enforce_documentary_question(question)
    result = ask(question, search_session=session)
    if result.status != "answered":
        return result
    try:
        interaction_id = save_answer_trace(session, account=account, result=result)
    except (SQLAlchemyError, ValueError) as exc:
        session.rollback()
        raise ServiceError(
            "unavailable", "history_unavailable",
            "L’historique est indisponible. La réponse n’a pas été enregistrée.",
        ) from exc
    return replace(result, interaction_id=interaction_id)


def answer_without_trace(question: str, *, session: Session) -> AnswerResult:
    """Réponse seule, sans cache ni historique (route `/answer` de T08)."""
    enforce_documentary_question(question)
    # T12 : les versions retirées ou non validées ne peuvent alimenter une réponse.
    passages = retrieve_eligible(question, limit=ANSWER_CANDIDATES, session=session)
    return answer_question(question, passages)


def personal_history(
    session: Session, *, account: Account,
) -> tuple[list[dict], dict[UUID, CatalogEntry]]:
    """Historique du compte et documents cités, lus en une seule requête."""
    history = history_entries(session, account=account)
    return history, documents_for_versions(session, list({
        citation.document_version_id
        for entry in history for citation in entry["citations"]
    }))
