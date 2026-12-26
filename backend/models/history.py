from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models.tables import Citation, DocumentVersion, Interaction
from business.safety import redact_identifiers


@dataclass(frozen=True)
class CitationInput:
    document_version_id: UUID
    page: int
    excerpt: str
    rank: int


def save_interaction(
    session: Session, *, user_id: UUID, question: str, answer: str,
    citations: tuple[CitationInput, ...] = (),
) -> Interaction:
    """Enregistre une question déjà masquée pour l'identité authentifiée."""
    interaction = Interaction(user_id=user_id, question=redact_identifiers(question),
                              answer=redact_identifiers(answer))
    for citation in citations:
        page_count = session.scalar(select(DocumentVersion.page_count).where(
            DocumentVersion.id == citation.document_version_id
        ))
        if page_count is None or not 1 <= citation.page <= page_count:
            raise ValueError("Page absente de la version citée")
    session.add(interaction)
    session.flush()
    session.add_all([
        Citation(
            interaction_id=interaction.id, document_version_id=citation.document_version_id,
            page=citation.page, excerpt=redact_identifiers(citation.excerpt), rank=citation.rank,
        ) for citation in citations
    ])
    session.flush()
    return interaction


def list_history(session: Session, *, user_id: UUID) -> list[Interaction]:
    return list(session.scalars(select(Interaction).where(
        Interaction.user_id == user_id
    ).order_by(Interaction.created_at.desc(), Interaction.id)))


def list_citations(session: Session, *, user_id: UUID, interaction_id: UUID) -> list[Citation]:
    return list(session.scalars(
        select(Citation).join(Interaction, Citation.interaction_id == Interaction.id)
        .where(Interaction.user_id == user_id, Interaction.id == interaction_id)
        .order_by(Citation.rank)
    ))


def purge_history(session: Session, *, retention_days: int, now: datetime | None = None) -> int:
    if retention_days < 1:
        raise ValueError("La durée de conservation doit être positive")
    cutoff = (now if now is not None else datetime.now(UTC)) - timedelta(days=retention_days)
    result = session.execute(delete(Interaction).where(Interaction.created_at < cutoff))
    return result.rowcount
