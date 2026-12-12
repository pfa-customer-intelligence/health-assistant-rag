"""Index persistant ChromaDB : un passage = un identifiant stable et ses métadonnées."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import chromadb

COLLECTION = "passages"


@dataclass(frozen=True)
class PassageRecord:
    id: str  # "<version_id>:<n° de passage>", stable d'une réindexation à l'autre
    text: str
    metadata: dict[str, str | int]


class EmbeddingModelMismatch(RuntimeError):
    pass


class PassageStore:
    def __init__(self, persist_directory: str | Path, embedding_model: str):
        if not str(persist_directory):
            raise ValueError("CHROMA_PERSIST_DIRECTORY doit être renseigné")
        self._client = chromadb.PersistentClient(
            path=str(persist_directory), settings=chromadb.Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            COLLECTION, metadata={"hnsw:space": "cosine", "embedding_model": embedding_model},
        )
        existing = (self._collection.metadata or {}).get("embedding_model")
        if existing != embedding_model:
            raise EmbeddingModelMismatch(
                f"L'index a été construit avec « {existing} » ; supprimer l'index pour passer à « {embedding_model} »."
            )

    @property
    def collection(self):
        return self._collection

    def count(self) -> int:
        return self._collection.count()

    def upsert_version(
        self, version_id: UUID, records: Sequence[PassageRecord], embeddings: Sequence[Sequence[float]],
    ) -> None:
        """Remplace tous les passages d'une version : idempotent, sans doublon ni reste."""
        if len(records) != len(embeddings):
            raise ValueError("Autant de vecteurs que de passages sont attendus")
        keep = {record.id for record in records}
        stale = [i for i in self._ids_of(version_id) if i not in keep]
        if stale:
            self._collection.delete(ids=stale)
        if records:
            self._collection.upsert(
                ids=[r.id for r in records], documents=[r.text for r in records],
                metadatas=[r.metadata for r in records], embeddings=[list(e) for e in embeddings],
            )

    def delete_version(self, version_id: UUID) -> int:
        ids = self._ids_of(version_id)
        if ids:
            self._collection.delete(ids=ids)
        return len(ids)

    def indexed_versions(self) -> dict[UUID, tuple[str, str]]:
        """Versions présentes dans l'index, avec la signature de leur indexation et
        l'empreinte de leurs métadonnées documentaires."""
        found: dict[UUID, tuple[str, str]] = {}
        got = self._collection.get(include=["metadatas"])
        for metadata in got["metadatas"] or []:
            found[UUID(str(metadata["version_id"]))] = (
                str(metadata.get("signature", "")), str(metadata.get("metadata_hash", "")),
            )
        return found

    def _ids_of(self, version_id: UUID) -> list[str]:
        return list(self._collection.get(where={"version_id": str(version_id)}, include=[])["ids"])
