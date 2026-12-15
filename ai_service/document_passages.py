"""Relecture des passages indexés d'une version, dans l'ordre du document (T09 et T10).

Seules les versions validées sont dans l'index (T06) : un résumé ou une classification ne peut donc
porter que sur un document validé. Le texte relu est celui des passages indexés, c'est-à-dire les
pages retenues du catalogue, et non le PDF entier.
"""

from uuid import UUID

from ai_service.indexing.store import PassageStore
from ai_service.search import Reference
from ai_service.summarize import SourcePassage


def _reference_from_metadata(metadata: dict) -> Reference:
    return Reference(
        document_id=UUID(metadata["document_id"]),
        version_id=UUID(metadata["version_id"]),
        reference=metadata.get("reference", ""),
        title=metadata["title"],
        source=metadata["source"],
        source_url=metadata.get("source_url", ""),
        page_start=metadata["page_start"],
        page_end=metadata["page_end"],
    )


def version_reference(store: PassageStore, version_id: UUID) -> Reference | None:
    """Métadonnées documentaires d'une version indexée, même sans passage sur la plage demandée."""
    found = store.collection.get(where={"version_id": str(version_id)}, include=["metadatas"])
    metadatas = found.get("metadatas") or []
    if not metadatas:
        return None
    # Premier passage du document, pour une référence représentative et déterministe.
    first = min(metadatas, key=lambda metadata: int(metadata.get("passage_index", 0)))
    return _reference_from_metadata(first)


def passages_of_version(
    store: PassageStore, version_id: UUID, first_page: int | None = None, last_page: int | None = None,
) -> list[SourcePassage]:
    """Passages d'une version, triés par rang. Avec des pages, ne garde que les passages qui
    recouvrent la plage demandée (un passage peut couvrir plusieurs pages)."""
    if first_page is not None and first_page < 1:
        raise ValueError("Les pages commencent à 1.")
    if last_page is not None and last_page < 1:
        raise ValueError("Les pages commencent à 1.")
    if first_page is not None and last_page is not None and first_page > last_page:
        raise ValueError("La première page doit précéder la dernière.")

    conditions: list[dict] = [{"version_id": str(version_id)}]
    if first_page is not None:
        conditions.append({"page_end": {"$gte": first_page}})
    if last_page is not None:
        conditions.append({"page_start": {"$lte": last_page}})
    where = conditions[0] if len(conditions) == 1 else {"$and": conditions}

    found = store.collection.get(where=where, include=["documents", "metadatas"])
    rows = sorted(
        zip(found["ids"], found["documents"], found["metadatas"], strict=True),
        key=lambda row: int(row[2]["passage_index"]),
    )
    return [
        SourcePassage(
            passage_id=passage_id,
            text=text,
            reference=_reference_from_metadata(metadata),
        )
        for passage_id, text, metadata in rows
    ]
