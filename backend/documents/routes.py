"""Routes FastAPI T12 : catalogue, dépôt, revue et accès aux sources."""

from collections.abc import Iterator
from datetime import date
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.auth.accounts import Account
from backend.auth.dependencies import require_admin, require_user
from backend.db.document_metadata import version_metadata
from backend.db.documents import DuplicateDocumentVersion
from backend.db.models import Document
from backend.db.session import make_session_factory, storage_root
from backend.documents import catalog
from backend.documents.indexing import SyncOutcome, synchronize
from backend.documents.pdf import MAX_PDF_BYTES, InvalidPdf, inspect_pdf

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])
ADMIN_ONLY = [Depends(require_admin)]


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


def get_session() -> Iterator[Session]:
    """Session courte par requête ; les fonctions T04 gardent leur propre transaction."""
    session = make_session_factory()()
    try:
        yield session
    finally:
        session.close()


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code, detail={"code": code, "message": message})


def _document_dto(entry: catalog.CatalogEntry) -> DocumentDTO:
    return DocumentDTO(
        document_id=entry.document_id, version_id=entry.version_id,
        reference=entry.reference, title=entry.title, source=entry.source,
        source_url=entry.source_url, publication_date=entry.publication_date,
        language=entry.language, category=entry.category, status=entry.status,
        version_number=entry.version_number, page_count=entry.page_count,
        created_at=entry.created_at.isoformat(),
        validated_at=entry.validated_at.isoformat() if entry.validated_at else None,
    )


def _mutation_dto(version, sync: SyncOutcome) -> MutationDTO:
    return MutationDTO(
        document_id=version.document_id, version_id=version.id, status=version.status,
        version_number=version.version_number, page_count=version.page_count,
        sync_status=sync.status, sync_indexed=sync.indexed, sync_removed=sync.removed,
        sync_error=sync.error,
    )


def _parse_date(value: str | None) -> date | None:
    if value is None or not value.strip():
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise _error(
            422, "invalid_metadata", "La date doit être au format ISO AAAA-MM-JJ.",
        ) from exc


@router.get("/documents")
def list_documents(
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_session)],
    category: Annotated[str | None, Query(max_length=40)] = None,
    language: Annotated[str | None, Query(max_length=20)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[DocumentDTO]:
    """Catalogue : versions validées pour les lecteurs, revue complète pour l'admin."""
    try:
        entries = catalog.list_catalog(
            session, account=account, category=category, language=language, search=q,
        )
    except catalog.InvalidMetadata as exc:
        raise _error(422, "invalid_metadata", str(exc)) from exc
    return [_document_dto(entry) for entry in entries]


@router.post("/documents", status_code=201, dependencies=ADMIN_ONLY)
def deposit_document(
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
    file: Annotated[UploadFile, File(description="PDF du document")],
    title: Annotated[str | None, Form()] = None,
    source: Annotated[str | None, Form()] = None,
    category: Annotated[str | None, Form()] = None,
    language: Annotated[str | None, Form()] = None,
    reference: Annotated[str | None, Form()] = None,
    source_url: Annotated[str | None, Form()] = None,
    publication_date: Annotated[str | None, Form()] = None,
    document_id: Annotated[UUID | None, Form()] = None,
) -> MutationDTO:
    """Nouveau document (métadonnées) ou nouvelle version (`document_id`).

    Le PDF est contrôlé côté serveur, le texte paginé est calculé puis la version
    est déposée en brouillon. La validation reste une étape administrateur distincte.
    """
    pdf = file.file.read(MAX_PDF_BYTES + 1)
    try:
        content = inspect_pdf(pdf)
        if not content.has_extractable_text:
            raise InvalidPdf("Le PDF ne contient aucun texte extractible.")
    except InvalidPdf as exc:
        raise _error(422, "invalid_pdf", str(exc)) from exc

    try:
        published = _parse_date(publication_date)
        if document_id is not None:
            document = session.get(Document, document_id, with_for_update=True)
            if document is None:
                raise _error(404, "document_not_found", "Document introuvable.")
            metadata = catalog.replacement_metadata(
                session, document=document, reference=reference, title=title, source=source,
                source_url=source_url, publication_date=published, category=category, language=language,
            )
        else:
            if not title or not source or not category:
                raise _error(
                    422, "invalid_metadata",
                    "Titre, source et catégorie sont obligatoires pour un nouveau document.",
                )
            document = catalog.create_document(
                session, reference=reference, title=title, source=source,
                source_url=source_url,
                publication_date=published,
                category=category, language=language or "fr",
            )
            metadata = version_metadata(document)
        version = catalog.deposit_pdf(
            session, storage_root(), document_id=document.id, actor=account,
            pdf=pdf, clean_text=content.text, page_count=content.page_count,
            source_metadata=metadata,
        )
    except DuplicateDocumentVersion as exc:
        session.rollback()
        raise _error(409, "duplicate_document", str(exc)) from exc
    except catalog.InvalidMetadata as exc:
        session.rollback()
        raise _error(422, "invalid_metadata", str(exc)) from exc
    except HTTPException:
        session.rollback()
        raise
    except ValueError as exc:
        session.rollback()
        raise _error(422, "invalid_deposit", "Le dépôt n'a pas pu être enregistré.") from exc

    return _mutation_dto(version, SyncOutcome("pending"))


@router.post("/documents/versions/{version_id}/validate", dependencies=ADMIN_ONLY)
def validate_version_route(
    version_id: UUID,
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> MutationDTO:
    """Valide un brouillon, remplace la version validée puis synchronise l'index."""
    try:
        version = catalog.validate(session, account=account, version_id=version_id)
        session.commit()
    except catalog.VersionNotFound as exc:
        session.rollback()
        raise _error(404, "version_not_found", str(exc)) from exc
    except (PermissionError, ValueError) as exc:
        session.rollback()
        raise _error(409, "invalid_transition", str(exc)) from exc

    sync = synchronize(session, storage_root(), version_id=version_id)
    return _mutation_dto(version, sync)


@router.post("/documents/versions/{version_id}/withdraw", dependencies=ADMIN_ONLY)
def withdraw_version_route(
    version_id: UUID,
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> MutationDTO:
    """Retire une version validée puis synchronise l'index."""
    try:
        version = catalog.withdraw(session, account=account, version_id=version_id)
        session.commit()
    except catalog.VersionNotFound as exc:
        session.rollback()
        raise _error(404, "version_not_found", str(exc)) from exc
    except (PermissionError, ValueError) as exc:
        session.rollback()
        raise _error(409, "invalid_transition", str(exc)) from exc

    sync = synchronize(session, storage_root(), version_id=version_id)
    return _mutation_dto(version, sync)


@router.post("/documents/index/reconcile", dependencies=ADMIN_ONLY)
def reconcile_index(
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> SyncOutcome:
    """Reprise idempotente après un échec de synchronisation (équivalent CLI T06)."""
    return synchronize(session, storage_root())


@router.get("/documents/versions/{version_id}/pdf")
def read_version_pdf(
    version_id: UUID,
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    """PDF d'une version selon les droits ; aucun chemin ni jeton dans l'URL."""
    try:
        content, filename = catalog.read_pdf(
            session, storage_root(), account=account, version_id=version_id,
        )
    except catalog.VersionNotFound as exc:
        raise _error(404, "version_not_found", "Document introuvable.") from exc
    except FileNotFoundError as exc:
        raise _error(404, "file_unavailable", "Le fichier source est indisponible.") from exc
    return Response(
        content=content, media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "private, no-store",
        },
    )
