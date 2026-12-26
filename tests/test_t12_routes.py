"""Tests T12 : droits d'accès et contrats des routes sans PostgreSQL."""

from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.auth.accounts import Account
from backend.controllers.access import require_admin, require_user
from backend.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def as_account(role: str) -> Account:
    return Account(uuid4(), f"{role}@example.invalid", "hash", role)


def override_auth(role: str) -> None:
    account = as_account(role)
    app.dependency_overrides[require_user] = lambda: account
    if role == "admin":
        app.dependency_overrides[require_admin] = lambda: account
    else:
        def forbidden():
            raise HTTPException(
                403, detail={"code": "forbidden", "message": "Rôle administrateur requis."},
            )
        app.dependency_overrides[require_admin] = forbidden


def test_catalog_requires_authentication(client):
    assert client.get("/api/v1/documents").status_code == 401


def test_mutations_are_forbidden_to_user(client):
    override_auth("user")
    response = client.post(
        "/api/v1/documents",
        files={"file": ("x.pdf", b"%PDF-1.4 broken", "application/pdf")},
        data={"title": "Titre", "source": "Source", "category": "suivi"},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "forbidden"


def test_invalid_pdf_is_rejected_for_admin(client):
    override_auth("admin")
    response = client.post(
        "/api/v1/documents",
        files={"file": ("x.pdf", b"pas un pdf", "application/pdf")},
        data={"title": "Titre", "source": "Source", "category": "suivi"},
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_pdf"


def test_invalid_category_is_rejected_for_admin(client):
    override_auth("admin")
    response = client.post(
        "/api/v1/documents",
        files={"file": ("x.pdf", b"%PDF-1.4", "application/pdf")},
        data={"title": "Titre", "source": "Source", "category": "inconnue"},
    )
    assert response.status_code == 422


def test_version_routes_require_authentication(client):
    version_id = uuid4()
    assert client.post(f"/api/v1/documents/versions/{version_id}/validate").status_code == 401
    assert client.post(f"/api/v1/documents/versions/{version_id}/withdraw").status_code == 401
    assert client.get(f"/api/v1/documents/versions/{version_id}/pdf").status_code == 401
    assert client.post("/api/v1/documents/index/reconcile").status_code == 401


def test_version_mutations_are_forbidden_to_user(client):
    override_auth("user")
    version_id = uuid4()
    assert client.post(
        f"/api/v1/documents/versions/{version_id}/validate"
    ).status_code == 403
    assert client.post(
        f"/api/v1/documents/versions/{version_id}/withdraw"
    ).status_code == 403
    assert client.post("/api/v1/documents/index/reconcile").status_code == 403


def test_literal_aliases_require_authentication(client):
    assert client.get("/api/documents").status_code == 401
    assert client.post("/api/questions", json={"question": "Mesure"}).status_code == 401
    assert client.get("/api/history").status_code == 401


def test_literal_aliases_serve_versioned_handlers(client, monkeypatch):
    override_auth("user")
    monkeypatch.setattr(
        "backend.services.documents.catalog.list_catalog",
        lambda session, *, account, category=None, language=None, search=None: [],
    )
    documents = client.get("/api/documents")
    assert documents.status_code == 200
    assert documents.json() == []


def test_pdf_route_encodes_unicode_filename(client, monkeypatch):
    override_auth("user")
    monkeypatch.setattr(
        "backend.services.documents.catalog.read_pdf",
        lambda *args, **kwargs: (b"%PDF-source", "Hypertension — étude.pdf"),
    )
    response = client.get(f"/api/v1/documents/versions/{uuid4()}/pdf")
    assert response.status_code == 200
    assert response.content == b"%PDF-source"
    assert "%E2%80%94" in response.headers["content-disposition"]
    assert response.headers["cache-control"] == "private, no-store"


def test_reconcile_reports_store_startup_failure(client, monkeypatch):
    override_auth("admin")

    class Session:
        def rollback(self):
            pass

    from backend.controllers.sessions import get_session
    app.dependency_overrides[get_session] = Session

    def unavailable(_embedder):
        raise OSError("internal-storage-path")

    monkeypatch.setattr("backend.services.indexing.default_store", unavailable)
    response = client.post("/api/v1/documents/index/reconcile")
    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert "internal-storage-path" not in response.text
