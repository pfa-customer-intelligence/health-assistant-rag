"""Métadonnées éditoriales de la version, avec repli pour les anciens dépôts."""

from backend.models.tables import Document, DocumentVersion


def version_metadata(document: Document, version: DocumentVersion | None = None) -> dict:
    if version is not None and version.source_metadata is not None:
        return version.source_metadata.copy()
    return {
        "title": document.title,
        "source": document.source,
        "source_url": document.source_url,
        "publication_date": (
            document.publication_date.isoformat() if document.publication_date else None
        ),
        "category": document.category,
        "language": document.language,
    }
