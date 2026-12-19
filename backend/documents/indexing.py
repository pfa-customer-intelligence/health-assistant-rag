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
    embedder = embedder or get_embedder()
    store = store or default_store(embedder)
    try:
        report: ReconcileReport = reconcile(session, root, store, embedder)
    except Exception as exc:
        session.rollback()
        return SyncOutcome("failed", error=f"{type(exc).__name__}: {exc}")
    failed = report.failed.get(version_id) if version_id is not None else None
    if failed:
        return SyncOutcome(
            "failed", indexed=len(report.indexed),
            removed=len(report.removed), error=failed,
        )
    if report.failed:
        return SyncOutcome(
            "failed",
            indexed=len(report.indexed),
            removed=len(report.removed),
            error="; ".join(f"{key}: {value}" for key, value in report.failed.items()),
        )
    return SyncOutcome(
        "synchronized",
        indexed=len(report.indexed),
        removed=len(report.removed),
    )
