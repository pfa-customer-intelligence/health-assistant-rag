"""Tests de T09 : le modèle Ollama est simulé, aucun service local n'est nécessaire."""

import json
from dataclasses import dataclass

import pytest

from ai_service import summarize
from ai_service.ollama import OllamaDiagnosticError
from ai_service.summarize import SourcePassage, summarize_passages


def passage(number: int, text: str = "Texte neutre sans chiffre.") -> SourcePassage:
    return SourcePassage(f"p{number}", text, {"page": number})


def reply(segments, status="summarized") -> str:
    return json.dumps({"status": status, "segments": segments}, ensure_ascii=False)


@pytest.fixture
def fake_model(monkeypatch):
    """Remplace generate : `script(prompt_dict, system)` renvoie la réponse JSON du modèle."""
    calls = []

    def install(script):
        def fake_generate(base_url, model, prompt, *, options, system=None, output_format=None):
            payload = json.loads(prompt)
            calls.append((payload, system))
            return script(payload, system)

        monkeypatch.setattr(summarize, "generate", fake_generate)
        monkeypatch.setattr(
            summarize, "local_model_configuration", lambda: ("http://localhost:11434", "qwen2.5:1.5b-instruct")
        )
        return calls

    return install


def test_short_document_one_call_with_citations(fake_model):
    calls = fake_model(lambda p, s: reply([
        {"text": "Le document explique la mesure.", "source_ids": [1, 2]},
        {"text": "Il rappelle la méthode.", "source_ids": [2]},
    ]))
    result = summarize_passages([passage(1), passage(2)])
    assert len(calls) == 1
    assert result.status == "summarized"
    assert result.summary == (
        "Le document explique la mesure. [1] [2]\n\nIl rappelle la méthode. [2]"
    )
    assert [(c.number, c.passage_id, c.reference) for c in result.citations] == [
        (1, "p1", {"page": 1}), (2, "p2", {"page": 2}),
    ]
    assert result.limits == [] and result.prompt_version == "summary-v3"
    assert result.passages_selected == 2 and result.passages_used == 2


def test_long_document_uses_several_steps_and_keeps_original_references(fake_model):
    def script(payload, system):
        if "passages" in payload:
            first = payload["passages"][0]["texte"].split(" x")[0]
            return reply([{"text": f"Résumé du {first}.", "source_ids": [1]}])
        return reply([{"text": "Résumé fusionné.", "source_ids": [1, 2, 3]}])

    calls = fake_model(script)
    # 12 passages de 3 000 caractères -> 4 groupes de 3 ; textes partiels distincts
    passages = [passage(n, f"passage {n} " + "x" * 2980) for n in range(1, 13)]
    result = summarize_passages(passages)
    assert len(calls) == 5                                         # 4 résumés partiels + 1 fusion
    assert result.status == "summarized"
    # Les références pointent vers le premier passage de chaque groupe, pas vers un résumé partiel
    assert [c.passage_id for c in result.citations] == ["p1", "p4", "p7"]
    assert any("plusieurs étapes" in limit for limit in result.limits)


@dataclass(frozen=True)
class PageReference:
    page_start: int
    page_end: int


def test_empty_group_is_reported_with_its_pages(fake_model, monkeypatch):
    def script(payload, system):
        if "passages" in payload:
            if payload["passages"][0]["texte"] == "Texte du groupe central.":
                return reply([], status="insufficient_content")
            return reply([{"text": f"Résumé : {payload['passages'][0]['texte']}", "source_ids": [1]}])
        return reply([{"text": "Résumé fusionné.", "source_ids": [1, 2]}])

    monkeypatch.setattr(summarize, "MAX_GROUP_PASSAGES", 4)
    calls = fake_model(script)
    texts = {1: "Début du document.", 5: "Texte du groupe central.", 9: "Fin du document."}
    passages = [
        SourcePassage(f"p{n}", texts.get(n, "Texte neutre sans chiffre."), PageReference(2 * n, 2 * n + 1))
        for n in range(1, 13)
    ]                                                              # 12 passages -> 3 groupes de 4
    result = summarize_passages(passages)
    assert len(calls) == 4                                         # 3 résumés partiels + 1 fusion
    assert result.status == "summarized"
    assert "Passages non résumés : pages 10 à 17." in result.limits
    assert any(limit.startswith("Document long") for limit in result.limits)
    assert [c.passage_id for c in result.citations] == ["p1", "p9"]


def test_batch_lost_during_merge_is_reported(fake_model, monkeypatch):
    monkeypatch.setattr(summarize, "MAX_GROUP_PASSAGES", 2)
    monkeypatch.setattr(summarize, "MAX_GROUP_PARTIALS", 4)
    merge_calls = []

    def script(payload, system):
        if "passages" in payload:
            texts = [item["texte"] for item in payload["passages"]]
            return reply([{"text": f"Résumé de {text}", "source_ids": [k]} for k, text in enumerate(texts, start=1)])
        merge_calls.append(payload)
        if len(merge_calls) == 1:
            return reply([], status="insufficient_content")
        return reply([{"text": "Résumé fusionné.", "source_ids": list(range(1, len(payload["resumes_partiels"]) + 1))}])

    fake_model(script)
    # 6 groupes de 2 passages, 2 segments partiels chacun : 12 segments, donc 3 lots de fusion
    result = summarize_passages([passage(n, f"passage {n}.") for n in range(1, 13)])
    assert result.status == "summarized"
    assert "Résumés partiels perdus à la fusion : passages 1 à 4." in result.limits
    assert not any(limit.startswith("Passages non résumés") for limit in result.limits)
    assert len(merge_calls) == 4                                   # 3 lots, puis 1 fusion finale


def test_more_than_the_maximum_uses_representative_passages(fake_model):
    def script(payload, system):
        return reply([{"text": "Résumé.", "source_ids": [1]}])

    calls = fake_model(script)
    result = summarize_passages([passage(n, f"court {n}") for n in range(1, 61)])
    assert result.status == "summarized"
    assert "Résumé appuyé sur 12 passages représentatifs sur 60." in result.limits
    assert result.passages_selected == 60 and result.passages_used == 12
    sent = [item["texte"] for payload, _ in calls for item in payload.get("passages", [])]
    assert len(sent) == 12 and sent[0] == "court 1" and sent[-1] == "court 60"


def test_unknown_source_id_is_rejected(fake_model):
    fake_model(lambda p, s: reply([{"text": "Résumé.", "source_ids": [9]}]))
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize_passages([passage(1)])
    assert error.value.code == "ollama_invalid_response"


def test_number_absent_from_cited_sources_is_never_shown(fake_model):
    fake_model(lambda p, s: reply([{"text": "Le seuil est de 150/90 mmHg.", "source_ids": [1]}]))
    result = summarize_passages([passage(1, "Le seuil est de 140/90 mmHg.")])
    assert (result.status, result.summary) == ("insufficient_content", None)


def test_number_present_in_cited_sources_is_accepted(fake_model):
    fake_model(lambda p, s: reply([{"text": "Le seuil est de 140/90 mmHg.", "source_ids": [1]}]))
    result = summarize_passages([passage(1, "Le seuil est de 140/90 mmHg.")])
    assert result.status == "summarized"


def test_decimal_comma_and_point_are_equivalent(fake_model):
    fake_model(lambda p, s: reply([{"text": "On compte 1.4 milliard d'adultes.", "source_ids": [1]}]))
    result = summarize_passages([passage(1, "On estime à 1,4 milliard le nombre d'adultes.")])
    assert result.status == "summarized"


@pytest.mark.parametrize("bad_text", ["Voir la source [1].", "Voir https://exemple.org pour le détail."])
def test_source_markers_written_by_the_model_are_never_shown(fake_model, bad_text):
    fake_model(lambda p, s: reply([{"text": bad_text, "source_ids": [1]}]))
    result = summarize_passages([passage(1)])
    assert (result.status, result.summary) == ("insufficient_content", None)


def test_no_passage_means_no_model_call(fake_model):
    calls = fake_model(lambda p, s: pytest.fail("le modèle ne doit pas être appelé"))
    result = summarize_passages([])
    assert calls == [] and result.status == "insufficient_content"
    assert result.summary is None and result.citations == []


def test_model_can_report_insufficient_content(fake_model):
    fake_model(lambda p, s: reply([], status="insufficient_content"))
    result = summarize_passages([passage(1)])
    assert result.status == "insufficient_content" and result.summary is None


def test_insufficient_content_with_segments_is_rejected(fake_model):
    fake_model(lambda p, s: reply([{"text": "Résumé.", "source_ids": [1]}], status="insufficient_content"))
    with pytest.raises(OllamaDiagnosticError):
        summarize_passages([passage(1)])


def test_summarized_without_segments_is_rejected(fake_model):
    fake_model(lambda p, s: reply([]))
    with pytest.raises(OllamaDiagnosticError):
        summarize_passages([passage(1)])


def test_invalid_json_is_rejected(fake_model):
    fake_model(lambda p, s: "ceci n'est pas du json")
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize_passages([passage(1)])
    assert error.value.code == "ollama_invalid_response"


def test_ollama_error_returns_no_summary(fake_model):
    def script(payload, system):
        raise OllamaDiagnosticError("ollama_unavailable")

    fake_model(script)
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize_passages([passage(1)])
    assert error.value.code == "ollama_unavailable"
