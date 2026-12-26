"""Service documentaire T12 : consultation, dépôt, validation, retrait et réindexation."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from backend.auth.accounts import Account
from backend.models.document_metadata import version_metadata
from backend.models.documents import DuplicateDocumentVersion
from backend.models.session import storage_root
from backend.models.tables import Document, DocumentVersion
from backend.services import catalog
from backend.services.errors import ServiceError
from backend.services.indexing import SyncOutcome, synchronize
from backend.services.pdf import InvalidPdf, inspect_pdf


@dataclass(frozen=True)
class DepositForm:
    """Champs saisis au dépôt ; `document_id` désigne le document à remplacer."""

    title: str | None = None
    source: str | None = None
    category: str | None = None
    language: str | None = None
    reference: str | None = None
    source_url: str | None = None
    publication_date: str | None = None
    document_id: UUID | None = None


def _parse_date(value: str | None) -> date | None:
    if value is None or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ServiceError(
            "invalid", "invalid_metadata", "La date doit être au format ISO AAAA-MM-JJ.",
        ) from exc


def list_documents(
    session: Session, *, account: Account, category: str | None, language: str | None,
    search: str | None,
) -> list[catalog.CatalogEntry]:
    try:
        return catalog.list_catalog(
            session, account=account, category=category, language=language, search=search,
        )
    except catalog.InvalidMetadata as exc:
        raise ServiceError("invalid", "invalid_metadata", str(exc)) from exc


def deposit(
    session: Session, *, account: Account, pdf: bytes, form: DepositForm,
) -> tuple[DocumentVersion, SyncOutcome]:
    """Contrôle le PDF puis dépose un brouillon ; la validation reste une étape distincte."""
    try:
        content = inspect_pdf(pdf)
        if not content.has_extractable_text:
            raise InvalidPdf("Le PDF ne contient aucun texte extractible.")
    except InvalidPdf as exc:
        raise ServiceError("invalid", "invalid_pdf", str(exc)) from exc

    try:
        document, metadata = _target_document(session, form)
        version = catalog.deposit_pdf(
            session, storage_root(), document_id=document.id, actor=account,
            pdf=pdf, clean_text=content.text, page_count=content.page_count,
            source_metadata=metadata,
        )
    except DuplicateDocumentVersion as exc:
        session.rollback()
        raise ServiceError("conflict", "duplicate_document", str(exc)) from exc
    except catalog.InvalidMetadata as exc:
        session.rollback()
        raise ServiceError("invalid", "invalid_metadata", str(exc)) from exc
    except ServiceError:
        session.rollback()
        raise
    except ValueError as exc:
        session.rollback()
        raise ServiceError(
            "invalid", "invalid_deposit", "Le dépôt n'a pas pu être enregistré.",
        ) from exc
    return version, SyncOutcome("pending")


def _target_document(session: Session, form: DepositForm) -> tuple[Document, dict]:
    """Document à compléter d'une nouvelle version, ou document créé pour ce dépôt."""
    published = _parse_date(form.publication_date)
    if form.document_id is not None:
        document = session.get(Document, form.document_id, with_for_update=True)
        if document is None:
            raise ServiceError("not_found", "document_not_found", "Document introuvable.")
        return document, catalog.replacement_metadata(
            session, document=document, reference=form.reference, title=form.title,
            source=form.source, source_url=form.source_url, publication_date=published,
            category=form.category, language=form.language,
        )
    if not form.title or not form.source or not form.category:
        raise ServiceError(
            "invalid", "invalid_metadata",
            "Titre, source et catégorie sont obligatoires pour un nouveau document.",
        )
    document = catalog.create_document(
        session, reference=form.reference, title=form.title, source=form.source,
        source_url=form.source_url, publication_date=published,
        category=form.category, language=form.language or "fr",
    )
    return document, version_metadata(document)


def validate(
    session: Session, *, account: Account, version_id: UUID,
) -> tuple[DocumentVersion, SyncOutcome]:
    return _change_status(catalog.validate, session, account=account, version_id=version_id)


def withdraw(
    session: Session, *, account: Account, version_id: UUID,
) -> tuple[DocumentVersion, SyncOutcome]:
    return _change_status(catalog.withdraw, session, account=account, version_id=version_id)


def _change_status(
    transition, session: Session, *, account: Account, version_id: UUID,
) -> tuple[DocumentVersion, SyncOutcome]:
    """Enregistre la transition, puis seulement ensuite aligne l'index."""
    try:
        version = transition(session, account=account, version_id=version_id)
        session.commit()
    except catalog.VersionNotFound as exc:
        session.rollback()
        raise ServiceError("not_found", "version_not_found", str(exc)) from exc
    except (PermissionError, ValueError) as exc:
        session.rollback()
        raise ServiceError("conflict", "invalid_transition", str(exc)) from exc
    return version, synchronize(session, storage_root(), version_id=version_id)


def reconcile(session: Session) -> SyncOutcome:
    return synchronize(session, storage_root())


def read_pdf(session: Session, *, account: Account, version_id: UUID) -> tuple[bytes, str]:
    try:
        return catalog.read_pdf(session, storage_root(), account=account, version_id=version_id)
    except catalog.VersionNotFound as exc:
        raise ServiceError("not_found", "version_not_found", "Document introuvable.") from exc
    except FileNotFoundError as exc:
        raise ServiceError(
            "not_found", "file_unavailable", "Le fichier source est indisponible.",
        ) from exc
