"""Vérifications hors ligne du socle et du contrat de diagnostic."""

import json
import os
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch
from uuid import uuid4

import httpx
from streamlit.testing.v1 import AppTest

from backend.auth.accounts import Account
from backend.auth.dependencies import require_admin
from backend.main import app


class DiagnosticTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://testserver"
        ))
        self.enterContext(patch.dict(os.environ, {
            "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
            "OLLAMA_MODEL": "qwen2.5:1.5b-instruct",
        }))
        # Le diagnostic est réservé aux administrateurs (T11) ; ces tests portent sur Ollama.
        app.dependency_overrides[require_admin] = lambda: Account(
            uuid4(), "admin@example.invalid", "hash", "admin",
        )

    async def asyncTearDown(self):
        app.dependency_overrides.pop(require_admin, None)

    async def test_health_without_ollama(self):
        with patch("backend.main.check_model") as model:
            response = await self.client.get("/api/v1/health")
        self.assertEqual(response.json(), {"status": "ok"})
        model.assert_not_called()

    async def test_uses_local_ollama_and_a_fixed_prompt(self):
        def respond(request):
            self.assertEqual(request.url, "http://127.0.0.1:11434/api/generate")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "qwen2.5:1.5b-instruct")
            self.assertEqual(payload["prompt"], "Réponds uniquement par le mot Bonjour.")
            self.assertFalse(payload["stream"])
            return httpx.Response(200, json={"done": True, "response": " Bonjour "})

        ollama_client = httpx.Client(
            base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(respond)
        )
        with patch("ai_service.ollama.httpx.Client", return_value=ollama_client):
            response = await self.client.post("/api/v1/diagnostics/model")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"model": "qwen2.5:1.5b-instruct", "reply": "Bonjour"})

    async def test_invalid_ollama_url_never_calls_the_model(self):
        with patch.dict(os.environ, {"OLLAMA_BASE_URL": "https://example.test:11434"}):
            with patch("backend.main.check_model") as model:
                response = await self.client.post("/api/v1/diagnostics/model")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"]["code"], "model_configuration")
        model.assert_not_called()

    async def test_distinguishes_missing_model_from_unavailable_ollama(self):
        def missing(request):
            return httpx.Response(404)

        def unavailable(request):
            raise httpx.ConnectError("not running", request=request)

        for transport, error in ((missing, "model_missing"), (unavailable, "ollama_unavailable")):
            with self.subTest(error=error):
                ollama_client = httpx.Client(
                    base_url="http://127.0.0.1:11434", transport=httpx.MockTransport(transport)
                )
                with patch("ai_service.ollama.httpx.Client", return_value=ollama_client):
                    response = await self.client.post("/api/v1/diagnostics/model")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["detail"]["code"], error)


class FrontendTests(TestCase):
    def test_frontend_triggers_only_the_backend_diagnostic(self):
        source = Path(__file__).resolve().parents[1] / "frontend" / "app.py"
        with patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": "http://127.0.0.1:8000"}):
            with patch("httpx.get", return_value=httpx.Response(
                200, json={"status": "ok"}, request=httpx.Request("GET", "http://127.0.0.1")
            )):
                with patch("httpx.post", return_value=httpx.Response(
                    200,
                    json={"model": "qwen2.5:1.5b-instruct", "reply": "Bonjour"},
                    request=httpx.Request("POST", "http://127.0.0.1"),
                )) as generate:
                    page = AppTest.from_file(str(source))
                    page.session_state["access_token"] = "jeton-de-test"
                    page.session_state["role"] = "admin"
                    page.run()
                    generate.assert_not_called()
                    page.button(key="check_model").click().run()
                    generate.assert_called_once_with(
                        "http://127.0.0.1:8000/api/v1/diagnostics/model",
                        headers={"Authorization": "Bearer jeton-de-test"},
                        timeout=95.0, trust_env=False,
                    )
        self.assertFalse(page.exception)
        self.assertEqual(page.success[-1].value, "Le modèle local a répondu.")
