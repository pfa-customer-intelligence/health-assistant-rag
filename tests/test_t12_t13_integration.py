"""Tests d'intégration T12/T13 sur PostgreSQL réel, isolé par schéma.

Nécessite TEST_DATABASE_URL (PostgreSQL) et une base joignable. Le test est ignoré
si la variable est absente ou si la connexion échoue. Il vérifie le cycle
dépôt → validation → retrait, l'éligibilité des passages, l'accès PDF authentifié
et l'isolation stricte de l'historique.
"""

import os
from io import BytesIO, StringIO
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import create_engine, select, text

from backend.auth import directory
from backend.auth.create_user import main as create_user_main
from backend.auth.directory import get_user_directory
from backend.db.history import CitationInput, save_interaction
from backend.db.models import User
from backend.db.session import database_url, make_session_factory
from backend.main import app

PASSWORD = "mot-de-passe-solide"


@pytest.fixture
def t12_database(monkeypatch, tmp_path):
    load_dotenv()
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL doit cibler PostgreSQL pour les tests d’intégration")
    url = database_url("TEST_DATABASE_URL")
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect():
            pass
    except Exception:
        engine.dispose()
        pytest.skip("PostgreSQL indisponible pour les tests d’intégration")
    schema = f"t12_t13_test_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", isolated_url.render_as_string(hide_password=False))
        monkeypatch.setenv("JWT_SECRET", "s" * 32)
        monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
        monkeypatch.setenv("DOCUMENT_STORAGE_DIR", str(tmp_path / "storage"))
        monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path / "chroma"))
        monkeypatch.setenv("EMBEDDING_MODEL", "hash")
        command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")
        app.dependency_overrides.pop(get_user_directory, None)
        directory._session_factory.cache_clear()
        try:
            yield
        finally:
            if directory._session_factory.cache_info().currsize:
                directory._session_factory().kw["bind"].dispose()
            directory._session_factory.cache_clear()
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


def make_pdf(label: str) -> bytes:
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, invariant=True)
    pdf.drawString(72, 720, label)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def create_account(email: str, role: str) -> None:
    code = create_user_main(
        ["--email", email, "--role", role],
        getpass_func=lambda _prompt: PASSWORD, stdout=StringIO(), stderr=StringIO(),
    )
    assert code == 0


def login(client: TestClient, email: str):
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_document_lifecycle_pdf_and_history_isolation(t12_database):
    create_account("lecteur@example.invalid", "user")
    create_account("autre@example.invalid", "user")
    create_account("admin@example.invalid", "admin")

    with TestClient(app) as client:
        admin = login(client, "admin@example.invalid")
        user = login(client, "lecteur@example.invalid")
        other = login(client, "autre@example.invalid")

        response = client.post(
            "/api/v1/documents",
            headers=admin,
            files={"file": ("doc.pdf", make_pdf("Hypertension fictive"), "application/pdf")},
            data={
                "title": "Document fictif", "source": "Organisme fictif",
                "category": "definition_mesure", "language": "fr",
            },
        )
        assert response.status_code == 201, response.text
        version_id = response.json()["version_id"]
        assert response.json()["status"] == "draft"

        # Un brouillon n'est ni visible ni téléchargeable par un lecteur.
        assert client.get("/api/v1/documents", headers=user).json() == []
        assert client.get(
            f"/api/v1/documents/versions/{version_id}/pdf", headers=user,
        ).status_code == 404

        validated = client.post(
            f"/api/v1/documents/versions/{version_id}/validate", headers=admin,
        )
        assert validated.status_code == 200, validated.text
        assert validated.json()["status"] == "validated"
        assert client.get("/api/v1/documents", headers=user).json()[0]["version_id"] == version_id
        pdf = client.get(f"/api/v1/documents/versions/{version_id}/pdf", headers=user)
        assert pdf.status_code == 200
        assert pdf.headers["content-type"] == "application/pdf"
        assert pdf.content.startswith(b"%PDF-")

        withdrawn = client.post(
            f"/api/v1/documents/versions/{version_id}/withdraw", headers=admin,
        )
        assert withdrawn.status_code == 200, withdrawn.text
        assert client.get("/api/v1/documents", headers=user).json() == []
        assert client.get(
            f"/api/v1/documents/versions/{version_id}/pdf", headers=user,
        ).status_code == 404

        # T15 contrôle les nouvelles écritures. Amorcer une interaction fictive
        # dans le stockage pour vérifier la lecture et l'isolation réelles.
        with make_session_factory()() as session:
            user_id = session.scalar(select(User.id).where(User.email == "lecteur@example.invalid"))
            saved = save_interaction(
                session, user_id=user_id, question="Question fictive", answer="Réponse fictive",
                citations=(CitationInput(UUID(version_id), 1, "Hypertension fictive", 1),),
            )
            interaction_id = str(saved.id)
            session.commit()
        history = client.get("/api/v1/history", headers=user).json()
        assert [entry["id"] for entry in history] == [interaction_id]
        assert history[0]["citations"][0]["title"] == "Document fictif"
        assert client.get("/api/v1/history", headers=other).json() == []


def test_search_and_answer_filter_withdrawn_versions(t12_database, monkeypatch):
    """Un passage retiré reste dans Chroma mais ne peut plus alimenter /answer."""
    create_account("lecteur@example.invalid", "user")
    create_account("admin@example.invalid", "admin")

    with TestClient(app) as client:
        admin = login(client, "admin@example.invalid")
        user = login(client, "lecteur@example.invalid")
        response = client.post(
            "/api/v1/documents", headers=admin,
            files={"file": ("doc.pdf", make_pdf("Question de contrôle"), "application/pdf")},
            data={"title": "Doc", "source": "Source", "category": "suivi"},
        )
        assert response.status_code == 201, response.text
        version_id = response.json()["version_id"]
        path = f"/api/v1/documents/versions/{version_id}"
        valid = client.post(f"{path}/validate", headers=admin)
        assert valid.status_code == 200, valid.text
        assert valid.json()["sync_status"] == "synchronized"

        from backend.documents.indexing import SyncOutcome
        monkeypatch.setattr(
            "backend.documents.routes.synchronize",
            lambda *args, **kwargs: SyncOutcome("failed", error="Panne fictive"),
        )
        query = {"question": "Question de contrôle"}
        assert client.post("/api/v1/search", headers=user, json=query).json()["status"] == "ok"
        removed = client.post(f"{path}/withdraw", headers=admin)
        assert removed.status_code == 200, removed.text
        assert removed.json()["sync_status"] == "failed"
        assert client.post("/api/v1/search", headers=user, json=query).json() == {
            "status": "no_results", "passages": [],
        }
        for endpoint in ("answer", "questions"):
            response = client.post(f"/api/v1/{endpoint}", headers=user, json=query)
            assert response.status_code == 200, response.text
            assert response.json()["status"] == "insufficient_evidence"
            assert response.json()["citations"] == []
