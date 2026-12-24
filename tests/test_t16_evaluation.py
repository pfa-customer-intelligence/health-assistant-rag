"""Évaluation T16 : décompte des échecs, des erreurs et des réponses sans preuve, sans Ollama."""

import json
from pathlib import Path
from uuid import uuid4

import pytest

import ai_service.rag
import ai_service.search
from ai_service.ollama import OllamaDiagnosticError
from ai_service.rag import AnswerResult, Citation
from ai_service.search import Reference, SearchHit, SearchResult
from scripts import evaluate_t16

CASE = {
    "id": "N01", "question": "Comment régler un dérailleur de vélo ?",
    "expected_answer_status": "insufficient_evidence",
}
REFERENCE = Reference(uuid4(), uuid4(), "DOC_T02_01", "Titre", "Source", "", 1, 2)
HIT = SearchHit("version:0", "Texte du passage", 0.6, REFERENCE)
ANSWERED = AnswerResult("answered", "Réponse. [1]", None, [Citation(1, HIT.passage_id, REFERENCE)])
REFUSED = AnswerResult("insufficient_evidence", None, "Message", [])


@pytest.fixture
def reply(monkeypatch):
    """La recherche trouve un passage ; la réponse du modèle est choisie par le test."""
    monkeypatch.setattr(ai_service.search, "search_passages", lambda *_: SearchResult("ok", [HIT]))

    def set_reply(outcome):
        def answer(*_):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome
        monkeypatch.setattr(ai_service.rag, "answer_question", answer)
    return set_reply


def test_no_evidence_passes_on_final_status_even_with_passages(reply):
    reply(REFUSED)
    results = evaluate_t16.evaluate_no_evidence([CASE], None, None, 4)
    assert results[0].passed
    assert results[0].details["search_status"] == "ok"
    assert results[0].details["distances"] == [HIT.distance]
    assert evaluate_t16.count_unsupported_answers(results) == {"count": 0, "case_ids": []}


def test_answered_no_evidence_case_is_an_unsupported_answer(reply):
    reply(ANSWERED)
    results = evaluate_t16.evaluate_no_evidence([CASE], None, None, 4)
    assert not results[0].passed
    assert evaluate_t16.count_unsupported_answers(results) == {"count": 1, "case_ids": ["N01"]}
    assert evaluate_t16.count_errors(results)["total"] == 0
    assert results[0].details["citations"][0]["passage_id"] == HIT.passage_id
    assert HIT.text not in json.dumps(results[0].details, ensure_ascii=False)


def test_model_error_is_counted_with_its_code(reply):
    reply(OllamaDiagnosticError("ollama_invalid_response", "source_inconnue"))
    results = evaluate_t16.evaluate_no_evidence([CASE], None, None, 4)
    assert not results[0].passed
    assert evaluate_t16.count_errors(results) == {
        "total": 1, "by_kind": {"no_evidence": 1},
        "by_code": {"ollama_invalid_response": 1},
        "by_reason": {"source_inconnue": 1}, "case_ids": ["N01"],
    }
    assert evaluate_t16.count_unsupported_answers(results)["count"] == 0


def test_rag_answer_without_expected_reference_is_counted_apart(reply):
    reply(ANSWERED)
    case = {"id": "R01", "question": "Question", "expected_status": "answered",
            "must_cite_references": ["DOC_T01_01"]}
    results = evaluate_t16.evaluate_rag([case], None, None, 4)
    assert not results[0].passed
    assert evaluate_t16.count_rag_without_expected(results) == {"count": 1, "case_ids": ["R01"]}


def test_removed_segments_are_totalled_by_reason():
    calls = [{"removal_reasons": {"nombre_absent": 1}}, {"removal_reasons": {}},
             {"removal_reasons": {"nombre_absent": 1, "texte_tronque": 1}}]
    assert evaluate_t16.removed_segments(calls) == {
        "removed_segments": 3, "removal_reasons": {"nombre_absent": 2, "texte_tronque": 1},
    }


def test_live_mode_without_index_fails_without_report(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path / "absent"))
    out = tmp_path / "rapports"
    assert evaluate_t16.main(["--mode", "live", "--out", str(out)]) == 1
    assert "index ChromaDB absent" in capsys.readouterr().err
    assert not out.exists() and not (tmp_path / "absent").exists()


def test_auto_mode_without_index_falls_back_to_static(monkeypatch, tmp_path):
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(tmp_path / "absent"))
    assert evaluate_t16.main(["--mode", "auto", "--out", str(tmp_path)]) == 0
    report = json.loads(next(tmp_path.glob("*.json")).read_text(encoding="utf-8"))
    assert {result["kind"] for result in report["results"]} == {"safety"}
    assert all(r["details"]["calls"] == [] and r["details"]["duration_s"] >= 0 for r in report["results"])
    assert report["metadata"]["cases_file"] == "data/evaluation/jeu_questions_t16.json"
    assert str(Path.home()) not in json.dumps(report)
