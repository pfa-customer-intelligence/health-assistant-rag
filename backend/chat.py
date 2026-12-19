"""Orchestration T13 : question, réponse sourcée et historique personnel.

La génération ne maintient pas de transaction d'écriture ouverte. La persistance T15
n'étant pas raccordée, seule la réponse utile assainie peut être persistée, via un
substitut explicite de masquage dans les tests. Aucun identifiant client n'est accepté.
"""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from ai_service.ollama import MODEL_ERRORS, OllamaDiagnosticError
from ai_service.rag import AnswerResult, answer_question
from ai_service.search import Reference, SearchResult
from backend.auth.accounts import Account
from backend.db.history import CitationInput
from backend.history import record_interaction
from backend.search import retrieve_eligible

HistoryPolicy = Literal["disabled", "sanitized_answers_only"]
HISTORY_POLICY: HistoryPolicy = "disabled"

DISCLAIMER = (
    "Information à but éducatif, ne remplace pas un avis médical. "
    "L’assistant ne pose pas de diagnostic et ne prescrit pas de traitement."
)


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
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _citation_inputs(
    result: AnswerResult, passages: SearchResult,
) -> tuple[CitationInput, ...]:
    by_passage = {hit.passage_id: hit for hit in passages.passages}
    inputs = []
    for rank, citation in enumerate(result.citations, start=1):
        hit = by_passage.get(citation.passage_id)
        if hit is None:
            return ()
        inputs.append(CitationInput(
            document_version_id=citation.reference.version_id,
            page=citation.reference.page_start,
            excerpt=_excerpt(hit.text),
            rank=rank,
        ))
    return tuple(inputs)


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


def ask(
    question: str, *, account: Account, search_session: Session,
    history_session: Session | None = None, persist: bool = False,
) -> ChatAnswer:
    """Recherche éligible, génération, puis persistance éventuelle sans verrou long."""
    passages = retrieve_eligible(question, session=search_session)
    result = answer_question(question, passages)

    interaction_id = None
    if persist and HISTORY_POLICY == "sanitized_answers_only" and result.status == "answered":
        if history_session is None or result.answer is None:
            raise ValueError("Persistance d'historique non configurée")
        interaction = record_interaction(
            history_session,
            account=account,
            question=question,
            answer=result.answer,
            citations=_citation_inputs(result, passages),
        )
        interaction_id = interaction.id

    return ChatAnswer(
        status=result.status, answer=result.answer, message=result.message,
        citations=_chat_citations(result, passages),
        prompt_version=result.prompt_version,
        disclaimer=DISCLAIMER, interaction_id=interaction_id,
    )


def history_entries(session: Session, *, account: Account) -> list[dict]:
    from backend.history import read_citations, read_history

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


def model_error(exc: OllamaDiagnosticError) -> tuple[int, dict[str, str]]:
    status, message = MODEL_ERRORS[exc.code]
    return status, {"code": exc.code, "message": message}
