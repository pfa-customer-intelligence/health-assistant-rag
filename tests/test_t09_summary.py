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
    assert result.limits == [] and result.prompt_version == "summary-v1"
    assert result.passages_selected == 2 and result.passages_used == 2


def test_long_document_uses_several_steps_and_keeps_original_references(fake_model):
    def script(payload, system):
        if "passages" in payload:
            return reply([{"text": "Résumé partiel.", "source_ids": [1]}])
        return reply([{"text": "Résumé fusionné.", "source_ids": [1, 2, 3]}])

    calls = fake_model(script)
    passages = [passage(n, "x" * 1000) for n in range(1, 15)]   # 14 passages -> 3 groupes
    result = summarize_passages(passages)
    assert len(calls) == 4                                         # 3 résumés partiels + 1 fusion
    assert result.status == "summarized"
    # Les références pointent vers le premier passage de chaque groupe, pas vers un résumé partiel
    assert [c.passage_id for c in result.citations] == ["p1", "p7", "p13"]
    assert any("plusieurs étapes" in limit for limit in result.limits)


@dataclass(frozen=True)
class PageReference:
    page_start: int
    page_end: int


def test_empty_group_is_reported_with_its_pages(fake_model):
    def script(payload, system):
        if "passages" in payload:
            if payload["passages"][0]["texte"] == "Texte du groupe central.":
                return reply([], status="insufficient_content")
            return reply([{"text": "Résumé partiel.", "source_ids": [1]}])
        return reply([{"text": "Résumé fusionné.", "source_ids": [1, 2]}])

    calls = fake_model(script)
    passages = [
        SourcePassage(
            f"p{n}",
            "Texte du groupe central." if 7 <= n <= 12 else "Texte neutre sans chiffre.",
            PageReference(2 * n, 2 * n + 1),
        )
        for n in range(1, 19)
    ]                                                              # 18 passages -> 3 groupes
    result = summarize_passages(passages)
    assert len(calls) == 4                                         # 3 résumés partiels + 1 fusion
    assert result.status == "summarized"
    assert "Passages non résumés : pages 14 à 25." in result.limits
    assert any(limit.startswith("Document long") for limit in result.limits)
    assert [c.passage_id for c in result.citations] == ["p1", "p13"]


def test_batch_lost_during_merge_is_reported(fake_model):
    merge_calls = []

    def script(payload, system):
        if "passages" in payload:
            return reply([{"text": "Résumé partiel.", "source_ids": [min(k, 6)]} for k in range(1, 8)])
        merge_calls.append(payload)
        if len(merge_calls) == 1:
            return reply([], status="insufficient_content")
        return reply([{"text": "Résumé fusionné.", "source_ids": list(range(1, len(payload["resumes_partiels"]) + 1))}])

    fake_model(script)
    result = summarize_passages([passage(n) for n in range(1, 19)])   # 3 groupes x 7 segments
    assert result.status == "summarized"
    # Le premier lot de fusion regroupe les six premiers résumés partiels, issus des passages 1 à 6
    assert "Résumés partiels perdus à la fusion : passages 1 à 6." in result.limits
    assert not any(limit.startswith("Passages non résumés") for limit in result.limits)
    assert len(merge_calls) == 5                                   # 4 lots, puis 1 fusion finale


def test_more_than_the_maximum_is_truncated_and_reported(fake_model):
    def script(payload, system):
        return reply([{"text": "Résumé.", "source_ids": [1]}])

    fake_model(script)
    result = summarize_passages([passage(n, "court") for n in range(1, 61)])
    assert result.status == "summarized"
    assert any("Seuls les 48 premiers passages sur 60" in limit for limit in result.limits)
    assert result.passages_selected == 60 and result.passages_used == 48


def test_unknown_source_id_is_rejected(fake_model):
    fake_model(lambda p, s: reply([{"text": "Résumé.", "source_ids": [9]}]))
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize_passages([passage(1)])
    assert error.value.code == "ollama_invalid_response"


def test_number_absent_from_cited_sources_is_rejected(fake_model):
    fake_model(lambda p, s: reply([{"text": "Le seuil est de 150/90 mmHg.", "source_ids": [1]}]))
    with pytest.raises(OllamaDiagnosticError):
        summarize_passages([passage(1, "Le seuil est de 140/90 mmHg.")])


def test_number_present_in_cited_sources_is_accepted(fake_model):
    fake_model(lambda p, s: reply([{"text": "Le seuil est de 140/90 mmHg.", "source_ids": [1]}]))
    result = summarize_passages([passage(1, "Le seuil est de 140/90 mmHg.")])
    assert result.status == "summarized"


def test_decimal_comma_and_point_are_equivalent(fake_model):
    fake_model(lambda p, s: reply([{"text": "On compte 1.4 milliard d'adultes.", "source_ids": [1]}]))
    result = summarize_passages([passage(1, "On estime à 1,4 milliard le nombre d'adultes.")])
    assert result.status == "summarized"


@pytest.mark.parametrize("bad_text", ["Voir la source [1].", "Voir https://exemple.org pour le détail."])
def test_source_markers_written_by_the_model_are_rejected(fake_model, bad_text):
    fake_model(lambda p, s: reply([{"text": bad_text, "source_ids": [1]}]))
    with pytest.raises(OllamaDiagnosticError):
        summarize_passages([passage(1)])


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
