"""Test d'intégration PostgreSQL de l'authentification T11, sans faux annuaire."""

import os
from io import StringIO
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend.auth import directory
from backend.auth.create_user import main as create_user_main
from backend.auth.directory import get_user_directory
from backend.models.session import database_url
from backend.main import app

PASSWORD = "mot-de-passe-solide"


@pytest.fixture
def auth_database(monkeypatch):
    load_dotenv()
    if not os.environ.get("TEST_DATABASE_URL"):
        pytest.skip("TEST_DATABASE_URL doit cibler PostgreSQL pour les tests d’intégration")
    url = database_url("TEST_DATABASE_URL")
    engine = create_engine(url, hide_parameters=True)
    schema = f"t11_test_{uuid4().hex}"
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        isolated_url = url.update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", isolated_url.render_as_string(hide_password=False))
        monkeypatch.setenv("JWT_SECRET", "s" * 32)
        monkeypatch.setenv("JWT_EXPIRE_MINUTES", "60")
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


def create_account(email: str, role: str) -> None:
    stdout, stderr = StringIO(), StringIO()
    code = create_user_main(
        ["--email", email, "--role", role], getpass_func=lambda _prompt: PASSWORD,
        stdout=stdout, stderr=stderr,
    )
    assert code == 0, stderr.getvalue()
    assert PASSWORD not in stdout.getvalue() + stderr.getvalue()


def login(client: TestClient, email: str, password: str = PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_me_and_roles_against_postgresql(auth_database):
    create_account("Lecteur@Example.invalid", "user")
    create_account("admin@example.invalid", "admin")

    with TestClient(app) as client:
        response = login(client, "lecteur@example.invalid")
        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["role"] == "user"
        user_headers = {"Authorization": f"Bearer {body['access_token']}"}

        me = client.get("/api/v1/auth/me", headers=user_headers)
        assert me.status_code == 200
        assert me.json()["email"] == "lecteur@example.invalid"
        assert me.json()["role"] == "user"

        wrong = login(client, "lecteur@example.invalid", "mauvais-mot-de-passe")
        assert wrong.status_code == 401
        assert wrong.json()["detail"]["code"] == "invalid_credentials"

        forbidden = client.post("/api/v1/diagnostics/model", headers=user_headers)
        assert forbidden.status_code == 403
        assert forbidden.json()["detail"]["code"] == "forbidden"

        admin = login(client, "admin@example.invalid")
        assert admin.status_code == 200
        admin_headers = {"Authorization": f"Bearer {admin.json()['access_token']}"}
        admin_me = client.get("/api/v1/auth/me", headers=admin_headers)
        assert admin_me.status_code == 200
        assert admin_me.json()["role"] == "admin"
