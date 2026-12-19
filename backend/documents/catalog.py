"""Catalogue documentaire T12 : DTO, droits de lecture et dépôt versionné."""

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.auth.accounts import Account
from backend.db.documents import (
    DuplicateDocumentVersion, deposit_version, read_file,
    validate_version, withdraw_version,
)
from backend.db.models import Document, DocumentVersion

CATEGORIES = (
    "definition_mesure", "facteurs_risque", "hygiene_vie",
    "traitements", "complications", "suivi",
)


class VersionNotFound(LookupError):
    pass


class InvalidMetadata(ValueError):
    pass


@dataclass(frozen=True)
class CatalogEntry:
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
    created_at: datetime
    validated_at: datetime | None


def _entry(version: DocumentVersion, document: Document) -> CatalogEntry:
    return CatalogEntry(
        document_id=document.id, version_id=version.id,
        reference=document.reference, title=document.title, source=document.source,
        source_url=document.source_url, publication_date=document.publication_date,
        language=document.language, category=document.category,
        status=version.status, version_number=version.version_number,
        page_count=version.page_count, created_at=version.created_at,
        validated_at=version.validated_at,
    )


def list_catalog(
    session: Session, *, account: Account, category: str | None = None,
    language: str | None = None, search: str | None = None,
) -> list[CatalogEntry]:
    """Vue lecteur : uniquement les versions validées en service.

    Vue administrateur : brouillons et versions retirées inclus, un par version.
    """
    if category is not None and category not in CATEGORIES:
        raise InvalidMetadata("Catégorie documentaire inconnue.")
    statement = select(DocumentVersion, Document).join(
        Document, DocumentVersion.document_id == Document.id,
    )
    if account.role != "admin":
        statement = statement.where(DocumentVersion.status == "validated")
    if category is not None:
        statement = statement.where(Document.category == category)
    if language is not None:
        statement = statement.where(Document.language == language)
    if search:
        pattern = f"%{search.strip().lower()}%"
        statement = statement.where(
            func.lower(Document.title).like(pattern)
            | func.lower(Document.source).like(pattern)
            | func.lower(func.coalesce(Document.reference, "")).like(pattern)
        )
    statement = statement.order_by(Document.title, DocumentVersion.version_number.desc())
    return [_entry(version, document) for version, document in session.execute(statement)]


def get_version(
    session: Session, *, account: Account, version_id: UUID,
) -> tuple[DocumentVersion, Document]:
    """Lecture d'une version selon les droits : brouillon/retrait réservés à l'admin."""
    row = session.execute(
        select(DocumentVersion, Document).join(
            Document, DocumentVersion.document_id == Document.id,
        ).where(DocumentVersion.id == version_id)
    ).first()
    if row is None:
        raise VersionNotFound("Version introuvable")
    version, document = row
    if account.role != "admin" and version.status != "validated":
        raise VersionNotFound("Version introuvable")
    return version, document


def read_pdf(
    session: Session, root: Path, *, account: Account, version_id: UUID,
) -> tuple[bytes, str]:
    """Lecture authentifiée d'une version ; contrôle le statut avant read_file."""
    version, document = get_version(session, account=account, version_id=version_id)
    content = read_file(root, version)
    return content, f"{document.title} — v{version.version_number}.pdf"


def create_document(
    session: Session, *, reference: str | None, title: str, source: str,
    source_url: str | None, publication_date: date | None, category: str,
    language: str,
) -> Document:
    """Crée le parent documentaire dans la transaction de l'appelant, sans commit."""
    if category not in CATEGORIES:
        raise InvalidMetadata("Catégorie documentaire inconnue.")
    if not title.strip() or not source.strip():
        raise InvalidMetadata("Le titre et la source sont obligatoires.")
    reference = reference.strip() or None if reference is not None else None
    if reference is not None and session.scalar(
        select(Document.id).where(Document.reference == reference)
    ) is not None:
        raise DuplicateDocumentVersion("Cette référence de catalogue existe déjà.")
    if publication_date is not None and publication_date > date.today():
        raise InvalidMetadata("La date de publication ne peut pas être future.")
    if not language.strip():
        raise InvalidMetadata("La langue est obligatoire.")
    source_url = source_url.strip() or None if source_url is not None else None
    document = Document(
        reference=reference, title=title.strip(), source=source.strip(),
        source_url=source_url, publication_date=publication_date,
        category=category, language=language.strip(),
    )
    session.add(document)
    session.flush()
    return document


def deposit_pdf(
    session: Session, root: Path, *, document_id: UUID, actor: Account,
    pdf: bytes, clean_text: str, page_count: int,
) -> DocumentVersion:
    """Dépose une version en brouillon ; la transaction dédiée est commitée par T04."""
    return deposit_version(
        session, root, document_id=document_id, created_by=actor.id,
        pdf=pdf, clean_text=clean_text, page_count=page_count,
    )


def validate(session: Session, *, account: Account, version_id: UUID) -> DocumentVersion:
    try:
        return validate_version(session, actor_id=account.id, version_id=version_id)
    except LookupError as exc:
        raise VersionNotFound(str(exc)) from exc


def withdraw(session: Session, *, account: Account, version_id: UUID) -> DocumentVersion:
    try:
        return withdraw_version(session, actor_id=account.id, version_id=version_id)
    except LookupError as exc:
        raise VersionNotFound(str(exc)) from exc


def documents_for_versions(
    session: Session, version_ids: list[UUID],
) -> dict[UUID, Document]:
    if not version_ids:
        return {}
    rows = session.execute(
        select(DocumentVersion, Document).join(
            Document, DocumentVersion.document_id == Document.id,
        ).where(DocumentVersion.id.in_(version_ids))
    )
    return {version.id: document for version, document in rows}
