from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.tables import Document, DocumentVersion, User


class DuplicateDocumentVersion(ValueError):
    pass


def _lock_document(session: Session, document_id: UUID) -> None:
    if session.scalar(select(Document.id).where(Document.id == document_id).with_for_update()) is None:
        raise LookupError("Document introuvable")


def deposit_version(
    session: Session, root: Path, *, document_id: UUID, created_by: UUID,
    pdf: bytes, clean_text: str, page_count: int,
    source_metadata: dict | None = None,
) -> DocumentVersion:
    """Dépose une version et valide sa propre transaction dans une session dédiée."""
    directory = None
    written = []
    try:
        _lock_document(session, document_id)
        digest = sha256(pdf).hexdigest()
        if session.scalar(select(DocumentVersion.id).where(
            DocumentVersion.document_id == document_id, DocumentVersion.sha256 == digest,
        )) is not None:
            raise DuplicateDocumentVersion("Ce PDF existe déjà pour ce document")

        last_number = session.scalar(
            select(DocumentVersion.version_number)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version_number.desc())
            .limit(1)
        )
        number = (last_number or 0) + 1
        relative_dir = Path("documents") / str(document_id) / f"v{number}"
        original = relative_dir / "original.pdf"
        cleaned = relative_dir / "clean.txt"
        version = DocumentVersion(
            document_id=document_id, version_number=number, sha256=digest,
            file_path=original.as_posix(), text_path=cleaned.as_posix(),
            mime_type="application/pdf", size_bytes=len(pdf), page_count=page_count,
            created_by=created_by, source_metadata=source_metadata,
        )
        session.add(version)
        session.flush()

        parent = _storage_path(root, relative_dir.parent)
        parent.mkdir(parents=True, exist_ok=True)
        candidate = parent / relative_dir.name
        candidate.mkdir()
        directory = candidate
        for relative_path, content in ((original, pdf), (cleaned, clean_text.encode("utf-8"))):
            path = directory / relative_path.name
            with path.open("xb") as output:
                written.append(path)
                output.write(content)
        session.commit()
        return version
    except Exception:
        try:
            for path in written:
                path.unlink()
            if directory is not None:
                directory.rmdir()
        finally:
            session.rollback()
        raise


def _storage_path(root: Path, relative_path: Path) -> Path:
    base = root.resolve()
    path = (base / relative_path).resolve()
    if relative_path.is_absolute() or not path.is_relative_to(base):
        raise ValueError("Chemin hors du stockage documentaire")
    return path


def read_file(root: Path, version: DocumentVersion, *, clean: bool = False) -> bytes:
    """Lecture interne pour le dépôt et la revue. Pour T06, utiliser read_for_index."""
    return _storage_path(root, Path(version.text_path if clean else version.file_path)).read_bytes()


def _admin_version(session: Session, actor_id: UUID, version_id: UUID) -> DocumentVersion:
    if session.scalar(select(User.role).where(User.id == actor_id)) != "admin":
        raise PermissionError("Rôle administrateur requis")
    document_id = session.scalar(
        select(DocumentVersion.document_id).where(DocumentVersion.id == version_id)
    )
    if document_id is None:
        raise LookupError("Version introuvable")
    _lock_document(session, document_id)
    return session.scalars(
        select(DocumentVersion).where(DocumentVersion.id == version_id)
        .execution_options(populate_existing=True)
    ).one()


def validate_version(session: Session, *, actor_id: UUID, version_id: UUID) -> DocumentVersion:
    version = _admin_version(session, actor_id, version_id)
    if version.status != "draft":
        raise ValueError("Seule une version en brouillon peut être validée")
    now = datetime.now(UTC)
    previous = session.scalar(select(DocumentVersion).where(
        DocumentVersion.document_id == version.document_id, DocumentVersion.status == "validated",
    ).execution_options(populate_existing=True))
    if previous is not None:
        previous.status = "withdrawn"
        previous.withdrawn_at = now
        session.flush()

    version.status = "validated"
    version.validated_by = actor_id
    version.validated_at = now
    session.flush()
    return version


def withdraw_version(session: Session, *, actor_id: UUID, version_id: UUID) -> DocumentVersion:
    version = _admin_version(session, actor_id, version_id)
    if version.status != "validated":
        raise ValueError("Seule une version validée peut être retirée")
    version.status = "withdrawn"
    version.withdrawn_at = datetime.now(UTC)
    session.flush()
    return version


def list_validated_versions(session: Session) -> list[DocumentVersion]:
    return list(session.scalars(
        select(DocumentVersion).where(DocumentVersion.status == "validated")
        .order_by(DocumentVersion.document_id).execution_options(populate_existing=True)
    ))


def read_for_index(session: Session, root: Path, *, version_id: UUID) -> str:
    version = session.scalar(
        select(DocumentVersion)
        .where(DocumentVersion.id == version_id, DocumentVersion.status == "validated")
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    if version is None:
        raise LookupError("Version validée introuvable")
    return read_file(root, version, clean=True).decode("utf-8")
