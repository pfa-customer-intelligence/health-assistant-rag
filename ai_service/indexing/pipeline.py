"""Pipeline T06 : versions validées (PostgreSQL) -> passages -> embeddings -> ChromaDB."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from ai_service.indexing.chunker import (
    CHUNKER_VERSION, MAX_TOKENS, MIN_TOKENS, OVERLAP_TOKENS, chunk_pages,
)
from ai_service.indexing.embedder import Embedder
from ai_service.indexing.pages import split_pages
from ai_service.indexing.store import PassageRecord, PassageStore
from backend.models.document_metadata import version_metadata
from backend.models.documents import list_validated_versions, read_for_index
from backend.models.tables import Document, DocumentVersion


def index_signature(embedder: Embedder) -> str:
    """Change dès que le découpage ou le modèle change : la version est alors réindexée."""
    return f"chunk{CHUNKER_VERSION}-{MIN_TOKENS}-{MAX_TOKENS}-{OVERLAP_TOKENS}|{embedder.name}"


def metadata_hash(metadata: dict, reference: str | None = None) -> str:
    """Empreinte des métadonnées documentaires : la version est réindexée si elles changent."""
    values = (
        metadata["title"], metadata["source"], metadata["source_url"],
        metadata["publication_date"], metadata["category"], metadata["language"], reference,
    )
    return sha256("|".join(value or "" for value in values).encode("utf-8")).hexdigest()


@dataclass
class ReconcileReport:
    indexed: list[UUID] = field(default_factory=list)
    removed: list[UUID] = field(default_factory=list)
    unchanged: list[UUID] = field(default_factory=list)
    failed: dict[UUID, str] = field(default_factory=dict)  # version -> type et message de l'erreur


def build_records(
    version: DocumentVersion, document: Document, text: str, signature: str, reference: str | None = None,
) -> list[PassageRecord]:
    passages = chunk_pages(split_pages(text))
    metadata = version_metadata(document, version)
    digest = metadata_hash(metadata, reference)
    records = []
    for passage in passages:
        fields: dict[str, str | int] = {
            "version_id": str(version.id), "document_id": str(document.id),
            "reference": reference or "", "title": metadata["title"], "source": metadata["source"],
            "source_url": metadata["source_url"] or "",
            "publication_date": metadata["publication_date"] or "",
            "category": metadata["category"], "language": metadata["language"],
            "version_number": version.version_number, "sha256": version.sha256,
            "page_start": passage.page_start, "page_end": passage.page_end,
            "passage_index": passage.index, "token_count": passage.token_count, "signature": signature,
            "metadata_hash": digest,
        }
        records.append(PassageRecord(f"{version.id}:{passage.index}", passage.text, fields))
    return records


def index_version(
    session: Session, root: Path, store: PassageStore, embedder: Embedder, version_id: UUID,
    reference: str | None = None,
) -> int:
    """Indexe (ou réindexe) une version validée. Retourne le nombre de passages."""
    text = read_for_index(session, root, version_id=version_id)  # refuse brouillon et retrait
    version = session.get(DocumentVersion, version_id)
    document = session.get(Document, version.document_id)
    records = build_records(version, document, text, index_signature(embedder), reference)
    # Libère les verrous de read_for_index avant le calcul des embeddings, qui peut durer des
    # minutes : validate_version et withdraw_version n'attendent pas.
    session.rollback()
    embeddings = embedder.embed([r.text for r in records]) if records else []
    store.upsert_version(version_id, records, embeddings)
    return len(records)


def reconcile(
    session: Session, root: Path, store: PassageStore, embedder: Embedder,
    references: Mapping[UUID, str] | None = None,
) -> ReconcileReport:
    """Aligne ChromaDB sur PostgreSQL, un rapprochement à la fois par base."""
    bind = session.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    # Une connexion dédiée garde le verrou même quand index_version termine
    # sa transaction de lecture. Aucun verrou de document pendant les embeddings.
    with engine.begin() as lock:
        lock.execute(text("SELECT pg_advisory_xact_lock(7132006)"))
        return _reconcile(session, root, store, embedder, references or {})


def _reconcile(
    session: Session, root: Path, store: PassageStore, embedder: Embedder,
    references: Mapping[UUID, str],
) -> ReconcileReport:
    report = ReconcileReport()
    signature = index_signature(embedder)
    validated = {v.id: v for v in list_validated_versions(session)}
    indexed = store.indexed_versions()

    for version_id in indexed.keys() - validated.keys():
        store.delete_version(version_id)
        report.removed.append(version_id)
    for version_id, version in validated.items():
        document = session.get(Document, version.document_id, populate_existing=True)
        # Référence source : celle de documents, sauf correspondance fournie par l'appelant.
        reference = references.get(version.document_id) or document.reference
        expected = (signature, metadata_hash(version_metadata(document, version), reference))
        if indexed.get(version_id) == expected:
            report.unchanged.append(version_id)
            continue
        try:
            index_version(session, root, store, embedder, version_id, reference)
        except (LookupError, FileNotFoundError, ValueError) as exc:
            # Une version en erreur n'arrête pas les autres. EmbeddingError remonte : sans
            # modèle d'embeddings, aucune version ne peut être indexée.
            session.rollback()
            report.failed[version_id] = f"{type(exc).__name__}: {exc}"
            continue
        report.indexed.append(version_id)
    return report


def chroma_directory() -> Path:
    value = os.environ.get("CHROMA_PERSIST_DIRECTORY") or "./data/chroma"
    return Path(value)
