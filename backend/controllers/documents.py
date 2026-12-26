"""Contrôleur T12 : catalogue, dépôt, revue et accès aux sources."""

from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy.orm import Session

from backend.auth.accounts import Account
from backend.controllers.access import require_admin, require_user
from backend.controllers.sessions import get_session
from backend.services import documents
from backend.services.indexing import SyncOutcome
from backend.services.pdf import MAX_PDF_BYTES
from backend.views.documents import DocumentDTO, MutationDTO, document_view, mutation_view

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_user)])
ADMIN_ONLY = [Depends(require_admin)]


@router.get("/documents")
def list_documents(
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_session)],
    category: Annotated[str | None, Query(max_length=40)] = None,
    language: Annotated[str | None, Query(max_length=20)] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
) -> list[DocumentDTO]:
    """Catalogue : versions validées pour les lecteurs, revue complète pour l'admin."""
    return [document_view(entry) for entry in documents.list_documents(
        session, account=account, category=category, language=language, search=q,
    )]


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
    # Un octet de plus que la limite suffit au service pour refuser un fichier trop gros.
    return mutation_view(*documents.deposit(
        session, account=account, pdf=file.file.read(MAX_PDF_BYTES + 1),
        form=documents.DepositForm(
            title=title, source=source, category=category, language=language,
            reference=reference, source_url=source_url, publication_date=publication_date,
            document_id=document_id,
        ),
    ))


@router.post("/documents/versions/{version_id}/validate", dependencies=ADMIN_ONLY)
def validate_version_route(
    version_id: UUID,
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> MutationDTO:
    """Valide un brouillon, remplace la version validée puis synchronise l'index."""
    return mutation_view(*documents.validate(session, account=account, version_id=version_id))


@router.post("/documents/versions/{version_id}/withdraw", dependencies=ADMIN_ONLY)
def withdraw_version_route(
    version_id: UUID,
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> MutationDTO:
    """Retire une version validée puis synchronise l'index."""
    return mutation_view(*documents.withdraw(session, account=account, version_id=version_id))


@router.post("/documents/index/reconcile", dependencies=ADMIN_ONLY)
def reconcile_index(
    account: Annotated[Account, Depends(require_admin)],
    session: Annotated[Session, Depends(get_session)],
) -> SyncOutcome:
    """Reprise idempotente après un échec de synchronisation (équivalent CLI T06)."""
    return documents.reconcile(session)


@router.get("/documents/versions/{version_id}/pdf")
def read_version_pdf(
    version_id: UUID,
    account: Annotated[Account, Depends(require_user)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    """PDF d'une version selon les droits ; aucun chemin ni jeton dans l'URL."""
    content, filename = documents.read_pdf(session, account=account, version_id=version_id)
    return Response(
        content=content, media_type="application/pdf",
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "private, no-store",
        },
    )
