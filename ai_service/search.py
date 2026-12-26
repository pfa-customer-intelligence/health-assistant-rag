"""Recherche sémantique dans l'index de passages T06."""

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from math import isfinite
from typing import Literal
from uuid import UUID

from ai_service.indexing.embedder import Embedder, EmbeddingError
from ai_service.indexing.store import PassageStore

DEFAULT_LIMIT = 4
MAX_LIMIT = 10
MAX_DISTANCE = 0.65
MAX_PER_DOCUMENT = 2


@dataclass(frozen=True)
class Reference:
    document_id: UUID
    version_id: UUID
    reference: str
    title: str
    source: str
    source_url: str
    page_start: int
    page_end: int


@dataclass(frozen=True)
class SearchHit:
    passage_id: str
    text: str
    distance: float
    reference: Reference
    language: str = ""


@dataclass(frozen=True)
class SearchResult:
    status: Literal["ok", "no_results"]
    passages: list[SearchHit]


def search_passages(
    question: str, limit: int, store: PassageStore, embedder: Embedder, *,
    eligible_versions: Callable[[Iterable[UUID]], set[UUID]] | None = None,
) -> SearchResult:
    """Filtre les distances faibles en pertinence et diversifie les documents."""
    if not question.strip() or not 1 <= limit <= MAX_LIMIT:
        raise ValueError("Une question et un nombre de passages valides sont requis.")

    candidates = store.count()
    if not candidates:
        return SearchResult("no_results", [])

    vectors = embedder.embed([question.strip()])
    if len(vectors) != 1 or not vectors[0] or not all(
        isinstance(value, (int, float)) and isfinite(value) for value in vectors[0]
    ) or not any(vectors[0]):
        raise EmbeddingError("embedding_invalid_response")

    rows = store.collection.query(
        query_embeddings=vectors, n_results=candidates,
        include=["documents", "metadatas", "distances"],
    )
    eligible = (
        eligible_versions(UUID(metadata["version_id"]) for metadata in rows["metadatas"][0])
        if eligible_versions is not None else None
    )
    passages = []
    counts: Counter[UUID] = Counter()
    for passage_id, passage, metadata, distance in zip(
        rows["ids"][0], rows["documents"][0], rows["metadatas"][0], rows["distances"][0],
        strict=True,
    ):
        if not isfinite(distance) or distance > MAX_DISTANCE:
            continue
        version_id = UUID(metadata["version_id"])
        if eligible is not None and version_id not in eligible:
            continue
        document_id = UUID(metadata["document_id"])
        if counts[document_id] >= MAX_PER_DOCUMENT:
            continue
        reference = Reference(
            document_id=document_id, version_id=version_id,
            reference=metadata.get("reference", ""), title=metadata["title"],
            source=metadata["source"], source_url=metadata.get("source_url", ""),
            page_start=metadata["page_start"], page_end=metadata["page_end"],
        )
        passages.append(SearchHit(passage_id, passage, distance, reference, metadata.get("language", "")))
        counts[document_id] += 1
        if len(passages) == limit:
            break
    return SearchResult("ok" if passages else "no_results", passages)
