"""Tests T13 : routes question/historique, isolation et absence de fuite."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.auth.accounts import Account
from backend.controllers.access import require_user
from backend.services.chat import ChatAnswer
from backend.main import app
from backend.controllers.sessions import get_search_session


class FakeSession:
    pass


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login_as(account):
    app.dependency_overrides[require_user] = lambda: account
    app.dependency_overrides[get_search_session] = lambda: FakeSession()


def test_question_requires_authentication(client):
    assert client.post("/api/v1/questions", json={"question": "Mesure"}).status_code == 401
    assert client.get("/api/v1/history").status_code == 401


def test_question_validation_rejects_blank_and_long_input(client):
    login_as(Account(uuid4(), "lecteur@example.invalid", "hash", "user"))
    assert client.post("/api/v1/questions", json={"question": "   "}).status_code == 422
    question = "question privee " * 200
    response = client.post("/api/v1/questions", json={"question": question})
    assert response.status_code == 422
    assert "question privee" not in response.text


def test_question_history_uses_authenticated_account(client, monkeypatch):
    account = Account(uuid4(), "lecteur@example.invalid", "hash", "user")
    login_as(account)
    seen = {}

    def fake_ask(question, *, search_session):
        return ChatAnswer(
            "answered", "Réponse", None, [], "rag-v3", "Information", None,
        )

    interaction_id = uuid4()

    def save_trace(session, *, account, result):
        seen["account"] = account
        assert result.status == "answered"
        return interaction_id

    monkeypatch.setattr("backend.services.chat.ask", fake_ask)
    monkeypatch.setattr("backend.services.chat.save_answer_trace", save_trace)
    response = client.post(
        "/api/v1/questions",
        json={"question": "Question", "user_id": str(uuid4())},
    )
    assert response.status_code == 200
    assert seen["account"].id == account.id
    assert response.json()["interaction_id"] == str(interaction_id)


def test_history_uses_authenticated_owner(client, monkeypatch):
    first = Account(uuid4(), "premier@example.invalid", "hash", "user")
    login_as(first)
    seen = {}

    def fake_entries(session, *, account):
        seen["account"] = account
        return []

    monkeypatch.setattr("backend.services.chat.history_entries", fake_entries)
    response = client.get("/api/v1/history")
    assert response.status_code == 200
    assert seen["account"].id == first.id
    assert response.json() == []


def test_question_upstream_error_has_no_answer_or_leak(client, monkeypatch, caplog):
    login_as(Account(uuid4(), "lecteur@example.invalid", "hash", "user"))
    secret_question = "question-sensible-123"

    def fail(*args, **kwargs):
        raise RuntimeError(secret_question)

    monkeypatch.setattr("backend.services.chat.ask", fail)
    response = client.post("/api/v1/questions", json={"question": secret_question})
    assert response.status_code == 500
    assert secret_question not in response.text
    assert secret_question not in caplog.text


def test_question_ollama_error_is_explicit(client, monkeypatch):
    from ai_service.ollama import OllamaDiagnosticError

    login_as(Account(uuid4(), "lecteur@example.invalid", "hash", "user"))
    monkeypatch.setattr(
        "backend.services.chat.ask",
        lambda *a, **k: (_ for _ in ()).throw(OllamaDiagnosticError("ollama_unavailable")),
    )
    response = client.post("/api/v1/questions", json={"question": "Mesure"})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ollama_unavailable"
    assert "answer" not in response.json()
