from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ai_service.indexing.store import PassageRecord, PassageStore
from ai_service.search import search_passages
from backend.controllers.access import require_user
from backend.main import app


@pytest.fixture(autouse=True)
def _authenticated_user():
    # Les tests portent sur la recherche ; l'authentification a ses propres tests T11.
    app.dependency_overrides[require_user] = lambda: None
    yield
    app.dependency_overrides.pop(require_user, None)


class ControlledEmbedder:
    name = "controlled"

    def embed(self, texts):
        axes = {"Question de contrôle A": [1, 0, 0], "Question de contrôle B": [0, 1, 0]}
        return [axes.get(text, [0, 0, 1]) for text in texts]


def add_document(store, title, vectors):
    document_id, version_id = uuid4(), uuid4()
    records = [
        PassageRecord(f"{version_id}:{i}", f"{title} — passage {i}", {
            "document_id": str(document_id), "version_id": str(version_id),
            "reference": f"REF-{title}", "title": title, "source": "Source fictive",
            "source_url": "https://example.org/document", "page_start": i + 1, "page_end": i + 2,
        })
        for i in range(len(vectors))
    ]
    store.upsert_version(version_id, records, vectors)
    return version_id


def test_rank_cap_and_page_references(tmp_path):
    store = PassageStore(tmp_path, ControlledEmbedder.name)
    add_document(store, "A", [[1, 0, 0]] * 3)
    version_b = add_document(store, "B", [[0.8, 0.6, 0]])
    version_c = add_document(store, "C", [[0, 1, 0]])
    result = search_passages("Question de contrôle A", 4, store, ControlledEmbedder())
    assert result.status == "ok"
    assert [hit.reference.title for hit in result.passages] == ["A", "A", "B"]
    assert [hit.distance for hit in result.passages] == sorted(hit.distance for hit in result.passages)
    assert result.passages[-1].reference.version_id == version_b
    assert result.passages[-1].reference.page_start == 1
    assert result.passages[-1].reference.page_end == 2
    assert result.passages[-1].reference.reference == "REF-B"
    result_b = search_passages("Question de contrôle B", 1, store, ControlledEmbedder())
    assert result_b.passages[0].reference.version_id == version_c


def test_weak_matches_are_explicit(tmp_path):
    store = PassageStore(tmp_path, ControlledEmbedder.name)
    add_document(store, "A", [[1, 0, 0]])
    result = search_passages("Hors corpus", 4, store, ControlledEmbedder())
    assert result.status == "no_results"
    assert result.passages == []


def test_cap_applies_to_whole_index(tmp_path):
    store = PassageStore(tmp_path, ControlledEmbedder.name)
    for title in ("A", "B", "C"):
        add_document(store, title, [[1, 0, 0]] * 20)
    version_d = add_document(store, "D", [[0.6, 0.8, 0]])
    result = search_passages("Question de contrôle A", 10, store, ControlledEmbedder())
    titles = [hit.reference.title for hit in result.passages]
    assert "D" in titles
    assert result.passages[-1].reference.version_id == version_d
    assert max(titles.count(title) for title in set(titles)) <= 2


def test_search_api_validation_and_empty_index(tmp_path, monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "hash")
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path))
    with TestClient(app) as client:
        assert client.post("/api/v1/search", json={"question": "  "}).status_code == 422
        assert client.post("/api/v1/search", json={"question": "Mesure", "limit": 11}).status_code == 422
        response = client.post("/api/v1/search", json={"question": "Mesure"})
    assert response.status_code == 200
    assert response.json() == {"status": "no_results", "passages": []}


def test_search_api_rejects_remote_embedding_server(monkeypatch):
    monkeypatch.setenv("EMBEDDING_MODEL", "bge-m3")
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://example.org")
    with TestClient(app) as client:
        response = client.post("/api/v1/search", json={"question": "Mesure"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "embedding_configuration"


def test_ineligible_passage_does_not_consume_result_limit(tmp_path):
    store = PassageStore(tmp_path, ControlledEmbedder.name)
    add_document(store, "Retire", [[1, 0, 0]])
    eligible = add_document(store, "Valide", [[0.8, 0.6, 0]])
    result = search_passages(
        "Question de contrôle A", 1, store, ControlledEmbedder(),
        eligible_versions=lambda ids: set(ids) & {eligible},
    )
    assert [hit.reference.version_id for hit in result.passages] == [eligible]
