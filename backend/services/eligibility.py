"""Éligibilité documentaire vérifiée dans PostgreSQL pour la recherche et le chat.

T06 peut laisser un passage périmé si une version est retirée pendant le calcul des
embeddings. Les passages ChromaDB sont donc recoupés avec PostgreSQL avant tout
affichage, génération ou plafonnement des résultats.
"""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai_service.search import SearchHit, SearchResult
from backend.models.tables import DocumentVersion


class EligibilityUnavailable(RuntimeError):
    """L'état documentaire PostgreSQL n'a pas pu être vérifié."""


def eligible_version_ids(session: Session, version_ids: Iterable[UUID]) -> set[UUID]:
    ids = list(set(version_ids))
    if not ids:
        return set()
    try:
        return set(session.scalars(
            select(DocumentVersion.id).where(
                DocumentVersion.id.in_(ids),
                DocumentVersion.status == "validated",
            )
        ))
    except Exception as exc:
        raise EligibilityUnavailable("État documentaire indisponible.") from exc


def filter_hits(session: Session, hits: list[SearchHit]) -> list[SearchHit]:
    """Écarte les passages dont la version n'est plus validée, en conservant l'ordre."""
    eligible = eligible_version_ids(session, [hit.reference.version_id for hit in hits])
    return [hit for hit in hits if hit.reference.version_id in eligible]


def filter_search_result(session: Session, result: SearchResult) -> SearchResult:
    passages = filter_hits(session, result.passages)
    status = "ok" if passages else "no_results"
    return SearchResult(status, passages)
