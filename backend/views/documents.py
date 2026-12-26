"""Vue T12 : forme du catalogue et des changements d'état renvoyés à la page."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from backend.services.catalog import CatalogEntry
from backend.services.indexing import SyncOutcome


class DocumentDTO(BaseModel):
    document_id: UUID
    version_id: UUID
    reference: str | None
    title: str
    source: str
    source_url: str | None
    publication_date: date | None
    language: str
    category: str
    status: str
    version_number: int
    page_count: int
    created_at: str
    validated_at: str | None


class MutationDTO(BaseModel):
    document_id: UUID
    version_id: UUID
    status: str
    version_number: int
    page_count: int
    sync_status: str
    sync_indexed: int
    sync_removed: int
    sync_error: str | None = None


def document_view(entry: CatalogEntry) -> DocumentDTO:
    return DocumentDTO(
        document_id=entry.document_id, version_id=entry.version_id,
        reference=entry.reference, title=entry.title, source=entry.source,
        source_url=entry.source_url, publication_date=entry.publication_date,
        language=entry.language, category=entry.category, status=entry.status,
        version_number=entry.version_number, page_count=entry.page_count,
        created_at=entry.created_at.isoformat(),
        validated_at=entry.validated_at.isoformat() if entry.validated_at else None,
    )


def mutation_view(version, sync: SyncOutcome) -> MutationDTO:
    return MutationDTO(
        document_id=version.document_id, version_id=version.id, status=version.status,
        version_number=version.version_number, page_count=version.page_count,
        sync_status=sync.status, sync_indexed=sync.indexed, sync_removed=sync.removed,
        sync_error=sync.error,
    )
