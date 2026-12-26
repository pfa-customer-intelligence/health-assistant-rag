"""A3 : raisons des refus, mesures des appels au modèle et journal sans texte."""

import json
import logging

import httpx
import pytest

from ai_service import classify, rag, summarize
from ai_service.ollama import (
    REFUSAL_REASONS, OllamaDiagnosticError, generate, model_call, refusal,
)
from ai_service.search import SearchHit, SearchResult
from ai_service.summarize import SourcePassage

MODEL = "qwen2.5:1.5b-instruct"
URL = "http://127.0.0.1:11434"
PASSAGE = "Texte confidentiel du passage : seuil de 140/90 mmHg."
QUESTION = "Quel est le seuil confidentiel de cette question ?"


@pytest.fixture
def ollama(monkeypatch):
    """Ollama simulé au niveau HTTP : `reply` choisit la réponse brute du service."""
    state = {"status": 200, "body": {}}

    def respond(request):
        return httpx.Response(state["status"], json=state["body"])

    real_client = httpx.Client
    monkeypatch.setenv("OLLAMA_BASE_URL", URL)
    monkeypatch.setenv("OLLAMA_MODEL", MODEL)
    monkeypatch.setattr("ai_service.ollama.httpx.Client", lambda **kwargs: real_client(
        base_url=URL, transport=httpx.MockTransport(respond),
    ))

    def set_reply(response, status=200, **measures):
        text = response if isinstance(response, str) else json.dumps(response, ensure_ascii=False)
        state.update(status=status, body={"done": True, "response": text, **measures})

    return set_reply


def ask():
    return rag.answer_question(QUESTION, SearchResult("ok", [SearchHit("p1", PASSAGE, 0.3, None)]))


def summarize_one():
    return summarize.summarize_passages([SourcePassage("p1", PASSAGE, None)])


def classify_one():
    return classify.classify_passages([SourcePassage("p1", PASSAGE, None)])


def classified(**changes):
    return {"status": "classified", "primary_category": "suivi", "secondary_categories": [],
            "evidence_ids": [1], "justification": "Thème du suivi.", **changes}


def segments(text="Le seuil est de 140/90 mmHg.", source=1, status="answered"):
    return {"status": status, "segments": [{"text": text, "source_ids": [source]}]}


@pytest.mark.parametrize(("call", "reply", "reason"), [
    (ask, "   ", "reponse_vide"),
    (ask, '{"status": "answered", "segm', "json_invalide"),
    (ask, {"status": "answered"}, "schema_invalide"),
    (ask, {"status": "answered", "segments": []}, "statut_incoherent"),
    (ask, segments(status="insufficient_evidence"), "statut_incoherent"),
    (ask, segments(source=9), "source_inconnue"),
    (ask, segments("Vous devez arrêter ce traitement."), "garde_fou"),
    (classify_one, classified(justification="Voir la source [1]."), "marqueur_interdit"),
    (classify_one, classified(justification="a" * 301), "texte_tronque"),
    (summarize_one, {"status": "summarized", "segments": []}, "statut_incoherent"),
    (classify_one, classified(evidence_ids=[]), "preuve_absente"),
    (classify_one, classified(primary_category=None), "categorie_incoherente"),
    (classify_one, classified(status="uncertain"), "statut_incoherent"),
])
def test_chaque_refus_porte_sa_raison(ollama, call, reply, reason):
    ollama(reply)
    with pytest.raises(OllamaDiagnosticError) as error:
        call()
    assert (error.value.code, error.value.reason) == ("ollama_invalid_response", reason)
    assert reason in REFUSAL_REASONS


def test_reponse_http_invalide(ollama):
    ollama("peu importe", status=500)
    with pytest.raises(OllamaDiagnosticError) as error:
        ask()
    assert (error.value.code, error.value.reason) == ("ollama_invalid_response", "reponse_http")


def test_sortie_coupee_meme_si_le_json_est_valide(ollama):
    ollama(segments(), done_reason="length")
    with pytest.raises(OllamaDiagnosticError) as error:
        ask()
    assert (error.value.code, error.value.reason) == ("ollama_invalid_response", "sortie_coupee")


def test_fusion_non_convergente(monkeypatch):
    # Une fusion par segment partiel : le nombre de segments ne baisse jamais.
    monkeypatch.setattr(summarize, "MAX_GROUP_PASSAGES", 1)
    monkeypatch.setattr(summarize, "MAX_GROUP_PARTIALS", 1)

    def copy(base_url, model, prompt, **kwargs):
        items = next(iter(json.loads(prompt).values()))
        return json.dumps(segments(items[0]["texte"], status="summarized"))

    monkeypatch.setattr(summarize, "generate", copy)
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize.summarize_passages([SourcePassage("p1", "Un.", None), SourcePassage("p2", "Deux.", None)])
    assert error.value.reason == "fusion_non_convergente"


def test_raison_inconnue_refusee():
    with pytest.raises(ValueError):
        refusal("texte libre")


def test_le_journal_donne_les_mesures_et_aucun_texte(ollama, caplog):
    caplog.set_level(logging.DEBUG)
    secret = "Phrase confidentielle générée par le modèle [1]."
    ollama(classified(justification=secret), done_reason="stop", eval_count=42, prompt_eval_count=900,
           load_duration=1_000_000_000, prompt_eval_duration=2_500_000_000, eval_duration=3_000_000_000)
    with pytest.raises(OllamaDiagnosticError):
        classify_one()
    ollama(segments(secret))
    ask()
    ollama(classified())
    classify_one()
    refused, removed, accepted = [r for r in caplog.records if hasattr(r, "model_call")]
    measures = {**refused.model_call}
    assert measures.pop("duration_s") >= 0
    assert measures == {
        "function": "classement", "model": MODEL, "reason": "marqueur_interdit", "done_reason": "stop",
        "removed_segments": 0, "removal_reasons": {},
        "prompt_tokens": 900, "output_tokens": 42, "load_s": 1.0, "prompt_s": 2.5, "output_s": 3.0,
    }
    assert "function=classement" in refused.getMessage() and " reason=marqueur_interdit" in refused.getMessage()
    assert removed.model_call["removal_reasons"] == {"marqueur_interdit": 1}
    assert " reason=- removed_segments=1 removal_reasons=marqueur_interdit:1 " in removed.getMessage()
    assert accepted.model_call["function"] == "classement" and accepted.model_call["reason"] is None
    for text in (QUESTION, PASSAGE, secret, "confidentiel", "Thème du suivi"):
        assert text.lower() not in caplog.text.lower()


def test_une_valeur_inattendue_d_ollama_n_entre_pas_dans_le_journal(ollama, caplog):
    caplog.set_level(logging.DEBUG)
    ollama("Bonjour", done_reason="texte recopié", eval_count="texte recopié")
    with model_call("diagnostic", MODEL):
        generate(URL, MODEL, "test", options={})
    [record] = [r for r in caplog.records if hasattr(r, "model_call")]
    assert (record.model_call["done_reason"], record.model_call["output_tokens"]) == (None, None)
    assert "recopié" not in caplog.text


def test_l_api_garde_le_meme_502(ollama, monkeypatch):
    from fastapi.testclient import TestClient

    from backend.controllers.access import require_user
    from backend.main import app
    from backend.controllers.sessions import get_search_session

    ollama(segments(source=9))
    monkeypatch.setattr("backend.services.chat.retrieve_eligible",
                        lambda question, **kwargs: SearchResult("ok", [SearchHit("p1", PASSAGE, 0.3, None)]))
    monkeypatch.setitem(app.dependency_overrides, require_user, lambda: None)
    monkeypatch.setitem(app.dependency_overrides, get_search_session, lambda: None)
    with TestClient(app) as client:
        response = client.post("/api/v1/answer", json={"question": QUESTION})
    assert response.status_code == 502
    assert response.json() == {"detail": {
        "code": "ollama_invalid_response", "message": "Le service IA a renvoyé une réponse invalide.",
    }}


def test_l_api_affiche_les_lignes_de_mesure():
    import backend.main  # noqa: F401

    model_logger = logging.getLogger("ai_service.ollama")
    assert model_logger.isEnabledFor(logging.INFO) and model_logger.handlers
