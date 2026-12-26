"""Service T09 : résumé d'un document validé ou d'une section (plage de pages)."""

from dataclasses import dataclass
from uuid import UUID

from ai_service.document_passages import passages_of_version, version_reference
from ai_service.indexing.store import PassageStore
from ai_service.search import Reference
from ai_service.summarize import (
    PROMPT_VERSION, Citation, SummaryStatus, select_passages, summarize_passages,
)


@dataclass(frozen=True)
class DocumentSummary:
    status: SummaryStatus
    version_id: UUID
    document_id: UUID | None
    reference: str
    title: str
    source: str
    source_url: str
    requested_first_page: int | None
    requested_last_page: int | None
    covered_first_page: int | None
    covered_last_page: int | None
    passages_selected: int
    passages_used: int
    summary: str | None
    message: str | None
    citations: list[Citation]
    limits: list[str]
    prompt_version: str = PROMPT_VERSION


def summarize_document(
    store: PassageStore, version_id: UUID, first_page: int | None = None, last_page: int | None = None,
) -> DocumentSummary:
    """Résume une version validée indexée, entière ou limitée à une plage de pages.

    Les pages demandées sont conservées dans le résultat avec les pages réellement couvertes
    par les passages transmis. Un document ou une section sans passage indexé donne
    ``insufficient_content`` sans appel au modèle."""
    passages = passages_of_version(store, version_id, first_page, last_page)
    result = summarize_passages(passages)
    identity: Reference | None = (
        passages[0].reference if passages else version_reference(store, version_id)
    )
    used = select_passages(passages)
    return DocumentSummary(
        status=result.status,
        version_id=version_id,
        document_id=identity.document_id if identity else None,
        reference=identity.reference if identity else "",
        title=identity.title if identity else "",
        source=identity.source if identity else "",
        source_url=identity.source_url if identity else "",
        requested_first_page=first_page,
        requested_last_page=last_page,
        covered_first_page=used[0].reference.page_start if used else None,
        covered_last_page=used[-1].reference.page_end if used else None,
        passages_selected=result.passages_selected,
        passages_used=result.passages_used,
        summary=result.summary,
        message=result.message,
        citations=result.citations,
        limits=result.limits,
        prompt_version=result.prompt_version,
    )
