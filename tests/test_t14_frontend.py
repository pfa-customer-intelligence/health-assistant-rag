from pathlib import Path
from unittest.mock import patch

import httpx
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "frontend" / "app.py"


def signed_in():
    page = AppTest.from_file(str(APP))
    page.session_state["role"] = "user"
    page.session_state["access_token"] = "jeton-test"
    return page


def health(url, **kwargs):
    return httpx.Response(200, json={"status": "ok"}, request=httpx.Request("GET", url))


def test_search_empty_feedback():
    def request(method, url, **kwargs):
        assert url.endswith("/api/v1/search")
        assert kwargs["json"] == {"question": "mesure", "limit": 4}
        assert kwargs["headers"]["Authorization"] == "Bearer jeton-test"
        return httpx.Response(200, json={"status": "no_results", "passages": []})

    with patch("httpx.get", side_effect=health), patch("httpx.request", side_effect=request):
        page = signed_in().run()
        page.sidebar.radio(key="navigation").set_value("Recherche").run()
        page.text_input[0].set_value("mesure")
        next(button for button in page.button if button.label == "Rechercher").click().run()
    assert not page.exception
    assert any("Aucun passage" in info.value for info in page.info)


def test_analysis_hides_drafts_and_displays_error():
    docs = [dict(version_id="v1", status="validated", title="Validé", source="Fictive", version_number=1, page_count=3),
            dict(version_id="v2", status="draft", title="Brouillon", source="Fictive", version_number=2, page_count=4)]

    def request(method, url, **kwargs):
        if url.endswith("/api/v1/documents"):
            return httpx.Response(200, json=docs)
        assert url.endswith("/api/v1/summarize")
        assert kwargs["json"] == {"version_id": "v1"}
        return httpx.Response(503, json={"detail": {"code": "ollama_unavailable", "message": "Modèle indisponible."}})

    with patch("httpx.get", side_effect=health), patch("httpx.request", side_effect=request):
        page = signed_in().run()
        page.sidebar.radio(key="navigation").set_value("Résumé et classification").run()
        assert page.selectbox[0].options == ["Validé · v1"]
        next(button for button in page.button if button.label == "Lancer l’analyse").click().run()
    assert not page.exception
    assert any("Modèle indisponible" in error.value for error in page.error)
