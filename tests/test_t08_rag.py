import json
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ai_service.indexing.embedder import HashEmbedder
from ai_service.indexing.store import PassageRecord, PassageStore
from ai_service.ollama import GENERATION_OPTIONS
from ai_service.search import SearchResult
from backend.controllers.access import require_user
from backend.main import app

QUESTION = "Question de contrôle sur le document exemple"
indexed_versions = set()


class EligibleSession:
    """Éligibilité T12 factice : seules les versions indexées restent validées."""

    def scalars(self, statement):
        return list(indexed_versions)


@pytest.fixture(autouse=True)
def _authenticated_user():
    # Les tests portent sur la réponse sourcée ; l'authentification est testée par T11.
    from backend.controllers.sessions import get_search_session

    app.dependency_overrides[require_user] = lambda: None
    app.dependency_overrides[get_search_session] = lambda: EligibleSession()
    yield
    app.dependency_overrides.pop(require_user, None)
    app.dependency_overrides.pop(get_search_session, None)
    indexed_versions.clear()


@pytest.fixture
def indexed_document(tmp_path, monkeypatch):
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("EMBEDDING_MODEL", "hash")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:1.5b-instruct")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    embedder = HashEmbedder()
    version = uuid4()
    record = PassageRecord(f"{version}:0", QUESTION, {
        "document_id": str(uuid4()), "version_id": str(version),
        "reference": "REF-TEST", "title": "Exemple", "source": "Source fictive",
        "source_url": "https://example.org/original", "page_start": 7, "page_end": 8,
    })
    store = PassageStore(tmp_path, embedder.name)
    store.upsert_version(version, [record], embedder.embed([record.text]))
    indexed_versions.add(version)
    return record


@pytest.fixture
def api():
    with TestClient(app) as client:
        yield client


def model_response(monkeypatch, payload, transport_status=200):
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(transport_status, json={"done": True, "response": json.dumps(payload)})

    local_client = httpx.Client(
        base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(reply),
    )
    monkeypatch.setattr("ai_service.ollama.httpx.Client", lambda **kwargs: local_client)
    return requests


def test_rag_cites_only_retrieved_passages(indexed_document, api, monkeypatch):
    requests = model_response(monkeypatch, {
        "status": "answered", "segments": [{"text": "Réponse issue du passage.", "source_ids": [1]}],
    })
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "answered"
    assert data["answer"] == "Réponse issue du passage. [1]"
    assert data["prompt_version"] == "rag-v3"
    citation, = data["citations"]
    assert citation["passage_id"] == indexed_document.id
    assert citation["reference"]["version_id"] == indexed_document.metadata["version_id"]
    assert citation["reference"]["page_start"] == 7
    request, = requests
    assert request.url == "http://127.0.0.1:11434/api/generate"
    body = json.loads(request.content)
    assert body["model"] == "qwen2.5:1.5b-instruct"
    assert body["system"]
    assert body["format"]["$defs"]["GeneratedSegment"]["properties"]["source_ids"]["items"] == {
        "type": "integer", "enum": [1],
    }
    assert body["options"] == {**GENERATION_OPTIONS, "num_predict": 1024}
    prompt = json.loads(body["prompt"])
    assert prompt == {
        "passages": [{"id": 1, "texte": QUESTION}], "question": QUESTION,
        "consigne": "Réponds en français, uniquement avec les passages.",
    }
    assert list(prompt) == ["passages", "question", "consigne"]


@pytest.mark.parametrize("status", ["clarification_required", "insufficient_evidence"])
def test_rag_handles_clarification_and_abstention(indexed_document, api, monkeypatch, status):
    model_response(monkeypatch, {"status": status, "segments": []})
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 200
    assert response.json()["status"] == status
    assert response.json()["answer"] is None
    assert response.json()["citations"] == []


@pytest.mark.parametrize("segments", [
    [],
    [{"text": "Source inventée.", "source_ids": [2]}],
    [{"text": "Source inventée.", "source_ids": [True]}],
])
def test_rag_fails_closed_when_model_invents_a_citation(indexed_document, api, monkeypatch, segments):
    model_response(monkeypatch, {"status": "answered", "segments": segments})
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 502
    assert response.json()["detail"]["code"] == "ollama_invalid_response"


def test_rag_does_not_call_model_when_search_is_empty(api, monkeypatch):
    monkeypatch.setattr("backend.services.chat.retrieve_eligible", lambda question, **kwargs: SearchResult("no_results", []))
    monkeypatch.setenv("OLLAMA_BASE_URL", "https://example.org")
    requests = model_response(monkeypatch, {})
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 200
    assert response.json()["status"] == "insufficient_evidence"
    assert response.json()["answer"] is None
    assert not requests


def test_rag_does_not_call_model_when_search_fails(api, monkeypatch):
    def unavailable(_question, **kwargs):
        raise HTTPException(503, detail={"code": "search_index_unavailable"})

    monkeypatch.setattr("backend.services.chat.retrieve_eligible", unavailable)
    requests = model_response(monkeypatch, {})
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 503
    assert "answer" not in response.json()
    assert not requests


def test_rag_returns_error_without_answer_on_ollama_failure(indexed_document, api, monkeypatch):
    model_response(monkeypatch, {}, transport_status=404)
    response = api.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "model_missing"
    assert "answer" not in response.json()
