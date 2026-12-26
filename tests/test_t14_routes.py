from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ai_service.document_classification import DocumentClassification
from ai_service.document_summary import DocumentSummary
from backend.controllers.access import require_user
from backend.main import app
from backend.controllers.sessions import get_search_session


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("route", ["/api/v1/summarize", "/api/summarize", "/api/v1/classify", "/api/classify", "/api/search"])
def test_auth_required(client, route):
    assert client.post(route, json={"version_id": str(uuid4()), "question": "mesure"}).status_code == 401


@pytest.mark.parametrize("status", ["draft", "withdrawn"])
def test_nonvalidated_version(client, status):
    session = Mock()
    session.get.return_value = SimpleNamespace(status=status)
    app.dependency_overrides.update({require_user: lambda: object(), get_search_session: lambda: session})
    assert client.post("/api/classify", json={"version_id": str(uuid4())}).status_code == 404


def test_page_range_and_classification(client, monkeypatch):
    version_id = uuid4()
    session = Mock()
    session.get.return_value = SimpleNamespace(status="validated", page_count=3)
    app.dependency_overrides.update({require_user: lambda: object(), get_search_session: lambda: session})
    result = DocumentClassification("classified", version_id, uuid4(), "ref", "titre", "source", "",
        "suivi", [], "Justification", None, [], [])
    monkeypatch.setattr("backend.services.document_analysis.PassageStore", Mock())
    monkeypatch.setattr("backend.services.document_analysis.classify_document", Mock(return_value=result))
    assert client.post("/api/summarize", json={"version_id": str(version_id), "last_page": 4}).status_code == 422
    response = client.post("/api/classify", json={"version_id": str(version_id)})
    assert response.status_code == 200
    assert response.json()["primary_category"] == "suivi"


def test_summary_returns_pages_and_rechecks_status(client, monkeypatch):
    version_id = uuid4()
    session = Mock()
    version = SimpleNamespace(status="validated", page_count=3)
    session.get.return_value = version
    app.dependency_overrides.update({require_user: lambda: object(), get_search_session: lambda: session})
    result = DocumentSummary("summarized", version_id, uuid4(), "REF", "Titre", "Source", "",
        1, 2, 1, 2, 2, 2, "Résumé documentaire", None, [], [])
    monkeypatch.setattr("backend.services.document_analysis.PassageStore", Mock())
    service = Mock(return_value=result)
    monkeypatch.setattr("backend.services.document_analysis.summarize_document", service)
    body = {"version_id": str(version_id), "first_page": 1, "last_page": 2}
    response = client.post("/api/v1/summarize", json=body)
    assert response.status_code == 200
    assert response.json()["covered_last_page"] == 2
    assert service.call_args.args[1:] == (version_id, 1, 2)
    session.get.side_effect = [version, SimpleNamespace(status="withdrawn")]
    assert client.post("/api/summarize", json=body).status_code == 404
