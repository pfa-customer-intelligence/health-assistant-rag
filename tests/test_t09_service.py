"""Tests du service T09 de bout en bout : index Chroma temporaire, modèle simulé."""

import json
from uuid import uuid4

import pytest

from ai_service import summarize
from ai_service.document_summary import summarize_document
from ai_service.indexing.store import PassageRecord, PassageStore
from ai_service.ollama import OllamaDiagnosticError

DOCUMENT_ID = uuid4()
VERSION_ID = uuid4()


def record(version_id, rank, text, page_start, page_end):
    metadata = {
        "version_id": str(version_id), "document_id": str(DOCUMENT_ID),
        "reference": "DOC_T01_01", "title": "Fiche mémo", "source": "HAS",
        "source_url": "https://exemple.test/fiche", "page_start": page_start,
        "page_end": page_end, "passage_index": rank,
    }
    return PassageRecord(f"{version_id}:{rank}", text, metadata)


@pytest.fixture
def store(tmp_path):
    index = PassageStore(tmp_path / "chroma", "hash")
    records = [
        record(VERSION_ID, 0, "Premier passage.", 1, 2),
        record(VERSION_ID, 1, "Deuxième passage.", 3, 4),
        record(VERSION_ID, 2, "Troisième passage.", 5, 6),
    ]
    index.upsert_version(VERSION_ID, records, [[1.0, 0.0]] * len(records))
    return index


@pytest.fixture
def fake_model(monkeypatch):
    calls = []

    def install(script):
        def fake_generate(base_url, model, prompt, *, options, system=None, output_format=None):
            payload = json.loads(prompt)
            calls.append((payload, system, options, output_format))
            return script(payload, system)

        monkeypatch.setattr(summarize, "generate", fake_generate)
        monkeypatch.setattr(
            summarize, "local_model_configuration",
            lambda: ("http://localhost:11434", "qwen2.5:1.5b-instruct"),
        )
        return calls

    return install


def reply(segments):
    return json.dumps({"status": "summarized", "segments": segments}, ensure_ascii=False)


def test_whole_document_identifies_document_and_pages(store, fake_model):
    calls = fake_model(lambda payload, system: reply([
        {"text": "Le document explique la mesure.", "source_ids": [1]},
        {"text": "Il précise le suivi.", "source_ids": [3]},
    ]))
    result = summarize_document(store, VERSION_ID)
    assert result.status == "summarized"
    assert result.version_id == VERSION_ID and result.document_id == DOCUMENT_ID
    assert (result.reference, result.title, result.source) == ("DOC_T01_01", "Fiche mémo", "HAS")
    assert result.source_url == "https://exemple.test/fiche"
    assert (result.requested_first_page, result.requested_last_page) == (None, None)
    assert (result.covered_first_page, result.covered_last_page) == (1, 6)
    assert (result.passages_selected, result.passages_used) == (3, 3)
    assert result.summary == "Le document explique la mesure. [1]\n\nIl précise le suivi. [2]"
    assert [c.reference.page_start for c in result.citations] == [1, 5]
    assert result.limits == [] and result.prompt_version == "summary-v3"
    assert len(calls) == 1
    payload, system, options, schema = calls[0]
    assert payload == {"passages": [
        {"id": 1, "texte": "Premier passage."},
        {"id": 2, "texte": "Deuxième passage."},
        {"id": 3, "texte": "Troisième passage."},
    ], "consigne": "Réponds en français."}
    assert system.startswith("Tu résumes des passages") and options["num_ctx"] == 8192
    assert {form["title"] for form in schema["anyOf"]} == {"GeneratedSummary"}
    assert schema["$defs"]["SummarySegment"]["properties"]["source_ids"]["items"]["enum"] == [1, 2, 3]


def test_section_keeps_requested_pages_and_overlapping_passages(store, fake_model):
    calls = fake_model(lambda payload, system: reply([
        {"text": "Passage deux.", "source_ids": [1]},
        {"text": "Passage trois.", "source_ids": [2]},
    ]))
    result = summarize_document(store, VERSION_ID, first_page=4, last_page=5)
    assert result.status == "summarized"
    assert (result.requested_first_page, result.requested_last_page) == (4, 5)
    assert (result.covered_first_page, result.covered_last_page) == (3, 6)
    assert (result.passages_selected, result.passages_used) == (2, 2)
    assert [c.reference.page_start for c in result.citations] == [3, 5]
    assert [p["texte"] for p in calls[0][0]["passages"]] == ["Deuxième passage.", "Troisième passage."]


def test_empty_section_keeps_identity_and_does_not_call_model(store, fake_model):
    calls = fake_model(lambda payload, system: pytest.fail("le modèle ne doit pas être appelé"))
    result = summarize_document(store, VERSION_ID, first_page=50, last_page=60)
    assert result.status == "insufficient_content"
    assert result.summary is None and result.citations == [] and result.message
    assert (result.document_id, result.title) == (DOCUMENT_ID, "Fiche mémo")
    assert (result.requested_first_page, result.requested_last_page) == (50, 60)
    assert (result.covered_first_page, result.covered_last_page) == (None, None)
    assert (result.passages_selected, result.passages_used) == (0, 0)
    assert calls == []


def test_unknown_version_is_insufficient_without_identity(store, fake_model):
    calls = fake_model(lambda payload, system: pytest.fail("le modèle ne doit pas être appelé"))
    result = summarize_document(store, uuid4())
    assert result.status == "insufficient_content"
    assert result.document_id is None and result.title == "" and result.reference == ""
    assert result.summary is None and result.citations == []
    assert calls == []


@pytest.mark.parametrize("first,last", [(0, 3), (None, 0), (5, 2)])
def test_invalid_page_range_is_rejected(store, fake_model, first, last):
    calls = fake_model(lambda payload, system: pytest.fail("le modèle ne doit pas être appelé"))
    with pytest.raises(ValueError):
        summarize_document(store, VERSION_ID, first_page=first, last_page=last)
    assert calls == []


def test_long_document_covers_its_first_and_last_pages(tmp_path, fake_model):
    index = PassageStore(tmp_path / "chroma", "hash")
    version_id = uuid4()
    records = [
        record(version_id, rank, f"Passage {rank}.", rank + 1, rank + 1)
        for rank in range(60)
    ]
    index.upsert_version(version_id, records, [[1.0, 0.0]] * len(records))

    def script(payload, system):
        return reply([{"text": "Résumé.", "source_ids": [1]}])

    fake_model(script)
    result = summarize_document(index, version_id)
    assert result.status == "summarized"
    assert (result.passages_selected, result.passages_used) == (60, 12)
    assert "Résumé appuyé sur 12 passages représentatifs sur 60." in result.limits
    assert (result.covered_first_page, result.covered_last_page) == (1, 60)


def test_model_failure_propagates_without_summary(store, fake_model):
    def script(payload, system):
        raise OllamaDiagnosticError("ollama_unavailable")

    fake_model(script)
    with pytest.raises(OllamaDiagnosticError) as error:
        summarize_document(store, VERSION_ID)
    assert error.value.code == "ollama_unavailable"
