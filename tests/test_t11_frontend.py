"""Tests Streamlit de la session authentifiée (T11, partie 5)."""

import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "frontend" / "app.py"
BASE = "http://127.0.0.1:8000"


def request(method: str, url: str) -> httpx.Request:
    return httpx.Request(method, url)


def health_response(url: str, **kwargs) -> httpx.Response:
    assert url == f"{BASE}/api/v1/health"
    return httpx.Response(200, json={"status": "ok"}, request=request("GET", url))


def button_keys(page: AppTest) -> list[str]:
    return [button.key for button in page.button if button.key is not None]


class FrontendSessionTests(TestCase):
    def test_login_form_is_shown_without_a_session(self):
        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}):
            with patch("httpx.get", side_effect=health_response):
                page = AppTest.from_file(str(APP)).run()
        self.assertFalse(page.exception)
        self.assertIn("login", button_keys(page))
        self.assertNotIn("check_model", button_keys(page))

    def test_login_stores_the_token_and_the_identity(self):
        def get(url, **kwargs):
            if url.endswith("/api/v1/auth/me"):
                self.assertEqual(kwargs["headers"], {"Authorization": "Bearer jeton-de-test"})
                return httpx.Response(200, json={
                    "id": "identite-1", "email": "admin@example.invalid", "role": "admin",
                }, request=request("GET", url))
            return health_response(url)

        def post(url, **kwargs):
            self.assertEqual(url, f"{BASE}/api/v1/auth/login")
            self.assertEqual(kwargs["json"], {
                "email": "admin@example.invalid", "password": "mot-de-passe-solide",
            })
            return httpx.Response(200, json={
                "access_token": "jeton-de-test", "token_type": "bearer",
                "expires_in": 3600, "role": "admin",
            }, request=request("POST", url))

        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}):
            with patch("httpx.get", side_effect=get), patch("httpx.post", side_effect=post):
                page = AppTest.from_file(str(APP)).run()
                page.text_input(key="login_email").input("admin@example.invalid")
                page.text_input(key="login_password").input("mot-de-passe-solide")
                page.button(key="login").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(page.session_state["access_token"], "jeton-de-test")
        self.assertEqual(page.session_state["role"], "admin")
        self.assertEqual(page.session_state["email"], "admin@example.invalid")
        self.assertIn("check_model", button_keys(page))

    def test_logout_clears_the_session(self):
        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}):
            with patch("httpx.get", side_effect=health_response):
                page = AppTest.from_file(str(APP))
                page.session_state["access_token"] = "jeton-de-test"
                page.session_state["role"] = "admin"
                page.session_state["email"] = "admin@example.invalid"
                page.run()
                page.button(key="logout").click().run()
        self.assertFalse(page.exception)
        self.assertNotIn("access_token", page.session_state)
        self.assertIn("login", button_keys(page))

    def test_a_regular_user_does_not_see_the_diagnostic(self):
        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}):
            with patch("httpx.get", side_effect=health_response):
                page = AppTest.from_file(str(APP))
                page.session_state["access_token"] = "jeton-de-test"
                page.session_state["role"] = "user"
                page.run()
        self.assertFalse(page.exception)
        self.assertNotIn("check_model", button_keys(page))
        self.assertTrue(any("réservé aux administrateurs" in info.value for info in page.info))

    def test_a_401_on_a_protected_call_clears_the_session(self):
        def post(url, **kwargs):
            self.assertEqual(url, f"{BASE}/api/v1/diagnostics/model")
            return httpx.Response(
                401, json={"detail": {"code": "not_authenticated"}},
                request=request("POST", url),
            )

        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}):
            with patch("httpx.get", side_effect=health_response), patch("httpx.post", side_effect=post):
                page = AppTest.from_file(str(APP))
                page.session_state["access_token"] = "jeton-expire"
                page.session_state["role"] = "admin"
                page.run()
                page.button(key="check_model").click().run()
        self.assertFalse(page.exception)
        self.assertNotIn("access_token", page.session_state)
        self.assertIn("login", button_keys(page))
