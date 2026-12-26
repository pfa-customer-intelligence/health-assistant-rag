"""Tests des routes d'authentification et des dépendances de rôle (T11, partie 2)."""

import os
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import uuid4

import httpx
from argon2 import PasswordHasher
from fastapi import HTTPException

from ai_service.search import SearchResult
from backend.auth.accounts import Account
from backend.controllers.access import require_admin, require_user
from backend.auth.directory import get_user_directory
from backend.auth.security import (
    JWT_AUDIENCE, JWT_ISSUER, create_access_token, decode_access_token, hash_password,
    verify_password,
)
from backend.main import app

SECRET = "s" * 32
PASSWORD = "mot-de-passe-solide"
WEAK_HASHER = PasswordHasher(
    time_cost=1, memory_cost=8 * 1024, parallelism=1, hash_len=32, salt_len=16,
)


def account(email: str, role: str, password_hash: str | None = None) -> Account:
    return Account(
        id=uuid4(), email=email, password_hash=password_hash or hash_password(PASSWORD),
        role=role,  # type: ignore[arg-type]
    )


class FakeDirectory:
    """Annuaire en mémoire pour tester la couche HTTP sans PostgreSQL."""

    def __init__(self, accounts: list[Account]) -> None:
        self.accounts = {item.id: item for item in accounts}
        self.updated: dict = {}

    def by_email(self, email: str) -> Account | None:
        return next((item for item in self.accounts.values() if item.email == email), None)

    def by_id(self, user_id):
        return self.accounts.get(user_id)

    def update_password_hash(self, user_id, password_hash: str) -> None:
        current = self.accounts[user_id]
        self.accounts[user_id] = Account(
            current.id, current.email, password_hash, current.role,
        )
        self.updated[user_id] = password_hash


class AuthRoutesTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.enterContext(patch.dict(os.environ, {
            "JWT_SECRET": SECRET, "JWT_EXPIRE_MINUTES": "60",
        }))
        self.user = account("lecteur@example.invalid", "user")
        self.admin = account("admin@example.invalid", "admin")
        self.directory = FakeDirectory([self.user, self.admin])
        app.dependency_overrides[get_user_directory] = lambda: self.directory
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://testserver"
        ))

    async def asyncTearDown(self):
        app.dependency_overrides.pop(get_user_directory, None)

    def token_for(self, item: Account, role: str | None = None) -> str:
        return create_access_token(item.id, role or item.role)  # type: ignore[arg-type]

    def auth_headers(self, item: Account, role: str | None = None) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token_for(item, role)}"}

    async def test_login_returns_a_signed_token_for_valid_credentials(self):
        response = await self.client.post("/api/v1/auth/login", json={
            "email": self.user.email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["token_type"], "bearer")
        self.assertEqual(body["expires_in"], 3600)
        self.assertEqual(body["role"], "user")
        self.assertNotIn("password", body)
        self.assertNotIn(PASSWORD, response.text)
        self.assertEqual(decode_access_token(body["access_token"]).user_id, self.user.id)

    async def test_login_normalizes_the_email(self):
        response = await self.client.post("/api/v1/auth/login", json={
            "email": "  LECTEUR@EXAMPLE.INVALID  ", "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)

    async def test_login_rejects_a_wrong_password(self):
        wrong = "mauvais-mot-de-passe"
        response = await self.client.post("/api/v1/auth/login", json={
            "email": self.user.email, "password": wrong,
        })
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "invalid_credentials")
        self.assertNotIn(wrong, response.text)
        self.assertNotIn(self.user.password_hash, response.text)

    async def test_login_does_not_reveal_whether_the_email_exists(self):
        wrong_password = await self.client.post("/api/v1/auth/login", json={
            "email": self.user.email, "password": "mauvais-mot-de-passe",
        })
        unknown_email = await self.client.post("/api/v1/auth/login", json={
            "email": "inconnu@example.invalid", "password": PASSWORD,
        })
        self.assertEqual(wrong_password.status_code, unknown_email.status_code)
        self.assertEqual(wrong_password.json(), unknown_email.json())

    async def test_login_upgrades_an_outdated_password_hash(self):
        weak = Account(uuid4(), "ancien@example.invalid", WEAK_HASHER.hash(PASSWORD), "user")
        self.directory = FakeDirectory([weak])
        response = await self.client.post("/api/v1/auth/login", json={
            "email": weak.email, "password": PASSWORD,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(weak.id, self.directory.updated)
        self.assertTrue(verify_password(self.directory.updated[weak.id], PASSWORD))

    async def test_login_reports_authentication_unavailable_without_a_secret(self):
        with patch.dict(os.environ, {"JWT_SECRET": "s" * 31}):
            response = await self.client.post("/api/v1/auth/login", json={
                "email": self.user.email, "password": PASSWORD,
            })
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "authentication_unavailable")

    async def test_me_requires_a_token(self):
        response = await self.client.get("/api/v1/auth/me")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "not_authenticated")
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    async def test_me_returns_the_identity_from_the_database(self):
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {self.token_for(self.user)}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "id": str(self.user.id), "email": self.user.email, "role": "user",
        })

    async def test_me_rejects_an_expired_token(self):
        expired = create_access_token(
            self.user.id, "user", now=datetime.now(UTC) - timedelta(minutes=61),
        )
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(expired, response.text)

    async def test_me_rejects_a_tampered_token(self):
        token = self.token_for(self.user)
        replacement = "A" if token[-1] != "A" else "B"
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token[:-1]}{replacement}"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(token, response.text)

    async def test_me_rejects_a_token_for_an_unknown_account(self):
        unknown = create_access_token(uuid4(), "user")
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {unknown}"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(unknown, response.text)

    async def test_database_role_overrides_the_token_role(self):
        token = self.token_for(self.admin, role="user")
        response = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "admin")

    async def test_role_guards(self):
        self.assertIs(require_user(self.user), self.user)
        self.assertIs(require_admin(self.admin), self.admin)
        with self.assertRaises(HTTPException) as raised:
            require_admin(self.user)
        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(raised.exception.detail["code"], "forbidden")

    async def test_search_requires_authentication(self):
        response = await self.client.post("/api/v1/search", json={"question": "Mesure"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "not_authenticated")

    async def test_answer_requires_authentication(self):
        response = await self.client.post("/api/v1/answer", json={"question": "Mesure"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["detail"]["code"], "not_authenticated")

    async def test_diagnostics_requires_authentication(self):
        response = await self.client.post("/api/v1/diagnostics/model")
        self.assertEqual(response.status_code, 401)

    async def test_diagnostics_forbids_a_regular_user(self):
        response = await self.client.post(
            "/api/v1/diagnostics/model", headers=self.auth_headers(self.user),
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"]["code"], "forbidden")

    async def test_diagnostics_allows_an_admin(self):
        with patch("backend.controllers.diagnostics.local_model_configuration", return_value=(
            "http://127.0.0.1:11434", "qwen2.5:1.5b-instruct",
        )), patch("backend.controllers.diagnostics.check_model", return_value={
            "model": "qwen2.5:1.5b-instruct", "reply": "Bonjour",
        }):
            response = await self.client.post(
                "/api/v1/diagnostics/model", headers=self.auth_headers(self.admin),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "model": "qwen2.5:1.5b-instruct", "reply": "Bonjour",
        })

    async def test_search_is_reachable_for_an_authenticated_user(self):
        with patch("backend.services.retrieval.retrieve", return_value=SearchResult("no_results", [])):
            response = await self.client.post(
                "/api/v1/search", json={"question": "Mesure"},
                headers=self.auth_headers(self.user),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "no_results", "passages": []})

    async def test_answer_is_reachable_for_an_authenticated_user(self):
        with patch("backend.services.chat.retrieve_eligible", return_value=SearchResult("no_results", [])):
            response = await self.client.post(
                "/api/v1/answer", json={"question": "Comment mesurer la tension à domicile ?"},
                headers=self.auth_headers(self.user),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "insufficient_evidence")

    async def test_health_stays_public(self):
        response = await self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})


class TokenClaimsTests(IsolatedAsyncioTestCase):
    def test_token_carries_the_documented_claims(self):
        import jwt

        self.enterContext(patch.dict(os.environ, {"JWT_SECRET": SECRET}))
        user_id = uuid4()
        token = create_access_token(user_id, "user")
        payload = jwt.decode(
            token, SECRET, algorithms=["HS256"], audience=JWT_AUDIENCE, issuer=JWT_ISSUER,
        )
        self.assertEqual(payload["sub"], str(user_id))
        self.assertEqual(payload["role"], "user")
        self.assertEqual(payload["type"], "access")
        self.assertEqual(payload["iss"], JWT_ISSUER)
        self.assertEqual(payload["aud"], JWT_AUDIENCE)
        self.assertIn("iat", payload)
        self.assertIn("exp", payload)
