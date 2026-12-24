"""Tests Streamlit T13 : chat, sources, historique, déconnexion et session expirée."""

import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "frontend" / "app.py"
BASE = "http://127.0.0.1:8000"


def request(method, url):
    return httpx.Request(method, url)


def health(url, **kwargs):
    return httpx.Response(200, json={"status": "ok"}, request=request("GET", url))


def button_keys(page):
    return [button.key for button in page.button if button.key is not None]


def private_answer():
    return {
        "status": "answered", "answer": "privé", "message": None,
        "citations": [], "prompt_version": "rag-v1",
        "disclaimer": "Information", "interaction_id": None,
    }


class ModelCallTimeoutTests(TestCase):
    """Délais longs de l'interface alignés sur OLLAMA_TIMEOUT_SECONDS (T18)."""

    def timeout(self, value, minimum):
        from frontend.client import model_call_timeout

        with patch.dict(os.environ, {}):
            os.environ.pop("OLLAMA_TIMEOUT_SECONDS", None)
            if value is not None:
                os.environ["OLLAMA_TIMEOUT_SECONDS"] = value
            return model_call_timeout(minimum)

    def test_default_is_ninety_seconds_plus_margin(self):
        self.assertEqual(self.timeout(None, 120.0), 150.0)
        self.assertEqual(self.timeout("", 95.0), 150.0)

    def test_configured_value_adds_sixty_seconds(self):
        self.assertEqual(self.timeout("300", 120.0), 360.0)
        self.assertEqual(self.timeout(" 300 ", 95.0), 360.0)

    def test_never_below_the_current_values(self):
        self.assertEqual(self.timeout("30", 120.0), 120.0)
        self.assertEqual(self.timeout("30", 95.0), 95.0)

    def test_invalid_value_keeps_the_current_values(self):
        for value in ("abc", "0", "-5", "nan", "inf"):
            with self.subTest(value=value):
                self.assertEqual(self.timeout(value, 120.0), 120.0)
                self.assertEqual(self.timeout(value, 95.0), 95.0)


class ChatFrontendTests(TestCase):
    def start(self, request_mock, role="user", token="jeton", extra_state=None):
        patches = [
            patch.dict(os.environ, {"ASSISTANT_API_BASE_URL": BASE}),
            patch("httpx.get", side_effect=health),
            patch("httpx.request", side_effect=request_mock),
        ]
        for active in patches:
            active.start()
        self.addCleanup(lambda: [active.stop() for active in reversed(patches)])
        page = AppTest.from_file(str(APP))
        page.session_state["access_token"] = token
        page.session_state["role"] = role
        for key, value in (extra_state or {}).items():
            page.session_state[key] = value
        page.run()
        return page

    def test_chat_displays_answer_and_sources(self):
        def request_mock(method, url, **kwargs):
            if url.endswith("/api/v1/questions"):
                assert method == "POST"
                assert kwargs["headers"] == {"Authorization": "Bearer jeton"}
                return httpx.Response(200, json={
                    "status": "answered", "answer": "Réponse documentaire. [1]",
                    "message": None,
                    "citations": [{
                        "number": 1, "passage_id": "v:0",
                        "document_id": "d", "version_id": "v",
                        "reference": "DOC_TEST", "title": "Document fictif",
                        "source": "Organisme fictif", "source_url": "",
                        "page_start": 2, "page_end": 2,
                        "excerpt": "Extrait fictif.",
                        "pdf_url": "/api/v1/documents/versions/v/pdf",
                    }],
                    "prompt_version": "rag-v1",
                    "disclaimer": "Information à but éducatif.",
                    "interaction_id": None,
                }, request=request("POST", url))
            raise AssertionError(url)

        page = self.start(request_mock)
        page.text_area(key="chat_question_input").input("Question fictive")
        page.button(key="ask_question").click().run()
        self.assertFalse(page.exception)
        self.assertTrue(any("Réponse documentaire" in md.value for md in page.markdown))
        self.assertTrue(any("Extrait fictif" in md.value for md in page.markdown))
        self.assertIn("chat_answer", page.session_state)

    def test_chat_waits_for_the_configured_model_timeout(self):
        for value, expected in ((None, 150.0), ("300", 360.0), ("abc", 120.0)):
            with self.subTest(value=value):
                timeouts = []

                def request_mock(method, url, **kwargs):
                    timeouts.append(kwargs["timeout"])
                    return httpx.Response(200, json=private_answer(), request=request("POST", url))

                with patch.dict(os.environ, {}):
                    os.environ.pop("OLLAMA_TIMEOUT_SECONDS", None)
                    if value is not None:
                        os.environ["OLLAMA_TIMEOUT_SECONDS"] = value
                    page = self.start(request_mock)
                    page.text_area(key="chat_question_input").input("Question fictive")
                    page.button(key="ask_question").click().run()
                self.assertFalse(page.exception)
                self.assertEqual(timeouts, [expected])

    def test_chat_shows_abstention(self):
        def request_mock(method, url, **kwargs):
            return httpx.Response(200, json={
                "status": "insufficient_evidence", "answer": None,
                "message": "Les passages disponibles ne permettent pas de répondre.",
                "citations": [], "prompt_version": "rag-v1",
                "disclaimer": "Information à but éducatif.", "interaction_id": None,
            }, request=request(method, url))

        page = self.start(request_mock)
        page.text_area(key="chat_question_input").input("Hors corpus")
        page.button(key="ask_question").click().run()
        self.assertTrue(any(
            "ne permettent pas de répondre" in warning.value
            for warning in page.warning
        ))

    def test_history_empty_state(self):
        def request_mock(method, url, **kwargs):
            if url.endswith("/api/v1/history"):
                return httpx.Response(200, json=[], request=request(method, url))
            raise AssertionError(url)

        page = self.start(request_mock)
        page.radio(key="navigation").set_value("Historique").run()
        self.assertFalse(page.exception)
        self.assertTrue(any(
            "Aucune interaction" in info.value for info in page.info
        ))

    def test_logout_clears_private_chat_state(self):
        page = self.start(
            lambda *a, **k: health(BASE), extra_state={
                "chat_answer": private_answer(),
                "chat_question_input": "question privée",
            },
        )
        page.button(key="logout").click().run()
        self.assertNotIn("access_token", page.session_state)
        self.assertNotIn("chat_answer", page.session_state)
        self.assertNotIn("chat_question_input", page.session_state)
        self.assertIn("login", button_keys(page))

    def test_401_on_history_clears_session(self):
        def request_mock(method, url, **kwargs):
            if url.endswith("/api/v1/history"):
                return httpx.Response(
                    401, json={"detail": {"code": "not_authenticated"}},
                    request=request(method, url),
                )
            raise AssertionError(url)

        page = self.start(
            request_mock, token="expire",
            extra_state={"chat_answer": private_answer()},
        )
        page.radio(key="navigation").set_value("Historique").run()
        self.assertNotIn("access_token", page.session_state)
        self.assertNotIn("chat_answer", page.session_state)
        page.run()
        self.assertIn("login", button_keys(page))


    def test_admin_index_actions_wait_and_report_an_unknown_outcome(self):
        calls = []

        def api(method, url, **kwargs):
            if url.endswith("/api/v1/documents"):
                return httpx.Response(200, json=[{
                    "version_id": "draft-id", "document_id": "doc-id",
                    "status": "draft", "version_number": 2, "title": "Brouillon",
                }])
            assert method == "POST"
            assert kwargs["timeout"].read is None
            assert kwargs["timeout"].connect == 30.0
            calls.append(url)
            if url.endswith("/validate"):
                raise httpx.ReadError("connexion interromptue")
            assert url.endswith("/reconcile")
            return httpx.Response(200, json={
                "status": "synchronized", "indexed": 1, "removed": 0,
            })

        page = self.start(api, role="admin")
        page.radio(key="navigation").set_value("Administration").run()
        page.button(key="validate_version").click().run()
        self.assertFalse(page.exception)
        self.assertTrue(any("Résultat inconnu" in item.value for item in page.warning))
        page.button(key="reconcile_index").click().run()
        self.assertFalse(page.exception)
        self.assertTrue(any("Index aligné" in item.value for item in page.success))
        self.assertEqual(len(calls), 2)

    def test_admin_selection_stays_on_the_version_after_validation(self):
        statuses = {"corpus-id": "validated", "brouillon-id": "draft"}
        transitions = []

        def api(method, url, **kwargs):
            if url.endswith("/api/v1/documents"):
                return httpx.Response(200, json=[{
                    "version_id": version_id, "document_id": f"doc-{version_id}",
                    "status": status, "version_number": 1, "title": f"Titre {version_id}",
                } for version_id, status in statuses.items()])
            assert method == "POST"
            version_id, action = url.rsplit("/", 2)[-2:]
            transitions.append((action, version_id))
            statuses[version_id] = {"validate": "validated", "withdraw": "withdrawn"}[action]
            return httpx.Response(200, json={
                "status": statuses[version_id], "sync_status": "synchronized",
                "sync_indexed": 1, "sync_removed": 0,
            })

        page = self.start(api, role="admin")
        page.radio(key="navigation").set_value("Administration").run()
        page.selectbox(key="review_version").select_index(1).run()
        page.button(key="validate_version").click().run()
        page.run()
        self.assertFalse(page.exception)
        self.assertTrue(any("version `brouillon-id`" in item.value for item in page.markdown))
        # Le navigateur renvoie le libellé : il doit recevoir celui du nouveau statut.
        sent = page.selectbox(key="review_version").proto
        self.assertTrue(sent.set_value)
        self.assertIn("Validé · brouillon-id", sent.raw_value)
        page.button(key="withdraw_version").click().run()
        self.assertFalse(page.exception)
        self.assertEqual(transitions, [("validate", "brouillon-id"), ("withdraw", "brouillon-id")])
        self.assertEqual(statuses["corpus-id"], "validated")
