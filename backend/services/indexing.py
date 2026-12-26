"""Synchronisation T06 déclenchée par les transitions T12."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from ai_service.indexing.embedder import Embedder, get_embedder
from ai_service.indexing.pipeline import ReconcileReport, chroma_directory, reconcile
from ai_service.indexing.store import PassageStore

SyncStatus = Literal["synchronized", "failed", "pending"]


@dataclass(frozen=True)
class SyncOutcome:
    status: SyncStatus
    indexed: int = 0
    removed: int = 0
    error: str | None = None


def default_store(embedder: Embedder) -> PassageStore:
    return PassageStore(chroma_directory(), embedder.name)


def synchronize(
    session: Session, root: Path, *, version_id: UUID | None = None,
    store: PassageStore | None = None, embedder: Embedder | None = None,
) -> SyncOutcome:
    """Aligne ChromaDB sur PostgreSQL après un commit réussi.

    Un échec ne modifie pas l'état documentaire : il est exposé comme `failed`
    et la reprise se fait par la même fonction ou `python -m ai_service.indexing`.
    """
    try:
        embedder = get_embedder() if embedder is None else embedder
        store = default_store(embedder) if store is None else store
        report: ReconcileReport = reconcile(session, root, store, embedder)
    except Exception:
        session.rollback()
        return SyncOutcome("failed", error="La synchronisation de l’index est indisponible.")
    failed = report.failed.get(version_id) if version_id is not None else None
    if failed:
        return SyncOutcome(
            "failed", indexed=len(report.indexed),
            removed=len(report.removed), error="La version n’a pas pu être indexée.",
        )
    if report.failed:
        return SyncOutcome(
            "failed",
            indexed=len(report.indexed),
            removed=len(report.removed),
            error=f"{len(report.failed)} version(s) n’ont pas pu être indexées.",
        )
    return SyncOutcome(
        "synchronized",
        indexed=len(report.indexed),
        removed=len(report.removed),
    )
