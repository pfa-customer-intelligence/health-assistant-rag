"""Tests T10 : classification documentaire, index Chroma temporaire et modèle simulé."""

import json
from uuid import uuid4

import pytest

from ai_service import classify
from ai_service.classify import (
    CATEGORIES, MAX_CHARS, MAX_PASSAGES, MESSAGE_INSUFFICIENT, MESSAGE_UNCERTAIN,
    ClassificationResult, classify_passages,
)
from ai_service.document_classification import classify_document
from ai_service.indexing.store import PassageRecord, PassageStore
from ai_service.ollama import GENERATION_OPTIONS, OllamaDiagnosticError
from ai_service.summarize import SourcePassage

DOCUMENT_ID = uuid4()
VERSION_ID = uuid4()


def record(version_id, rank, text, page_start=None, page_end=None):
    page = rank + 1
    metadata = {
        "version_id": str(version_id), "document_id": str(DOCUMENT_ID),
        "reference": "DOC_T01_01", "title": "Fiche mémo", "source": "HAS",
        "source_url": "https://exemple.test/fiche",
        "page_start": page if page_start is None else page_start,
        "page_end": page if page_end is None else page_end,
        "passage_index": rank,
    }
    return PassageRecord(f"{version_id}:{rank}", text, metadata)


@pytest.fixture
def store(tmp_path):
    index = PassageStore(tmp_path / "chroma", "hash")
    records = [
        record(VERSION_ID, 0, "La tension artérielle se mesure au repos.", 1, 2),
        record(VERSION_ID, 1, "Un appareil validé est recommandé.", 3, 4),
        record(VERSION_ID, 2, "La mesure est répétée avant de conclure.", 5, 6),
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

        monkeypatch.setattr(classify, "generate", fake_generate)
        monkeypatch.setattr(
            classify, "local_model_configuration",
            lambda: ("http://localhost:11434", "qwen2.5:1.5b-instruct"),
        )
        return calls

    return install


def reply(payload):
    return json.dumps(payload, ensure_ascii=False)


def classified(primary="definition_mesure", secondary=None, evidence=None, justification=None):
    return {
        "status": "classified", "primary_category": primary,
        "secondary_categories": secondary or [], "evidence_ids": evidence or [1],
        "justification": justification or "Les passages portent sur ce thème.",
    }


def test_validated_document_is_classified_with_evidence(store, fake_model):
    calls = fake_model(lambda payload, system: reply(classified(evidence=[1, 3])))
    result = classify_document(store, VERSION_ID)
    assert result.status == "classified"
    assert result.version_id == VERSION_ID and result.document_id == DOCUMENT_ID
    assert (result.reference, result.title, result.source) == ("DOC_T01_01", "Fiche mémo", "HAS")
    assert result.primary_category == "definition_mesure"
    assert result.secondary_categories == [] and result.message is None
    assert result.justification == "Les passages portent sur ce thème."
    assert [e.passage_id for e in result.evidence] == [f"{VERSION_ID}:0", f"{VERSION_ID}:2"]
    assert [e.reference.page_start for e in result.evidence] == [1, 5]
    assert result.limits == [] and result.prompt_version == "classification-v2"
    assert (result.passages_selected, result.passages_used) == (3, 3)

    payload, system, options, schema = calls[0]
    assert payload == {"passages": [
        {"id": 1, "texte": "La tension artérielle se mesure au repos."},
        {"id": 2, "texte": "Un appareil validé est recommandé."},
        {"id": 3, "texte": "La mesure est répétée avant de conclure."},
    ]}
    for code in CATEGORIES:
        assert code in system
    assert "uncertain" in system and "secondary_categories" in system
    assert "statut de validation médicale" in system
    assert options == {**GENERATION_OPTIONS, "num_predict": 512}
    # Une forme par statut : la génération ne peut ni oublier la preuve d'un classement, ni
    # donner une catégorie à un document incertain.
    classified_form, uncertain_form = (form["properties"] for form in schema["anyOf"])
    # Le modèle nomme le thème avant de choisir le statut.
    assert list(classified_form)[:2] == list(uncertain_form)[:2] == ["justification", "status"]
    for form in (classified_form, uncertain_form):
        assert form["evidence_ids"]["items"] == {"type": "integer", "enum": [1, 2, 3]}
    assert classified_form["status"]["enum"] == ["classified"]
    assert classified_form["primary_category"]["anyOf"] == [{"enum": list(CATEGORIES)}]
    assert classified_form["evidence_ids"]["minItems"] == 1
    assert uncertain_form["status"]["enum"] == ["uncertain"]
    assert uncertain_form["primary_category"]["anyOf"] == [{"type": "null"}]
    assert uncertain_form["secondary_categories"]["maxItems"] == 0


@pytest.mark.parametrize("category", CATEGORIES)
def test_six_controlled_single_theme_examples(store, fake_model, category):
    fake_model(lambda payload, system: reply(classified(primary=category)))
    result = classify_document(store, VERSION_ID)
    assert result.status == "classified"
    assert result.primary_category == category
    assert result.secondary_categories == []


def test_multitheme_document_keeps_primary_and_secondary_categories(store, fake_model):
    fake_model(lambda payload, system: reply(classified(
        primary="hygiene_vie", secondary=["facteurs_risque", "traitements"], evidence=[2],
        justification="Le document traite surtout des habitudes de vie et des traitements.",
    )))
    result = classify_document(store, VERSION_ID)
    assert result.status == "classified"
    assert result.primary_category == "hygiene_vie"
    assert result.secondary_categories == ["facteurs_risque", "traitements"]
    assert [e.passage_id for e in result.evidence] == [f"{VERSION_ID}:1"]


def test_repeated_and_primary_categories_are_removed_from_the_secondary_ones(store, fake_model):
    fake_model(lambda payload, system: reply(classified(
        primary="definition_mesure", secondary=["suivi", "definition_mesure", "suivi"],
    )))
    result = classify_document(store, VERSION_ID)
    assert result.status == "classified" and result.primary_category == "definition_mesure"
    assert result.secondary_categories == ["suivi"]


def test_uncertain_response_is_explicit_and_never_forces_a_category(store, fake_model):
    fake_model(lambda payload, system: reply({
        "status": "uncertain", "primary_category": None, "secondary_categories": [],
        "evidence_ids": [], "justification": "Les passages ne tranchent pas entre deux thèmes.",
    }))
    result = classify_document(store, VERSION_ID)
    assert result.status == "uncertain"
    assert result.primary_category is None and result.secondary_categories == []
    assert result.justification == "Les passages ne tranchent pas entre deux thèmes."
    assert result.message == MESSAGE_UNCERTAIN and result.evidence == []
    assert result.prompt_version == "classification-v2"


def test_uncertain_can_cite_ambiguous_passages(store, fake_model):
    fake_model(lambda payload, system: reply({
        "status": "uncertain", "primary_category": None, "secondary_categories": [],
        "evidence_ids": [1, 2], "justification": "Deux thèmes sont présents sans dominante.",
    }))
    result = classify_document(store, VERSION_ID)
    assert result.status == "uncertain"
    assert [e.passage_id for e in result.evidence] == [f"{VERSION_ID}:0", f"{VERSION_ID}:1"]


def test_unknown_version_is_insufficient_without_model_call(store, fake_model):
    calls = fake_model(lambda payload, system: pytest.fail("le modèle ne doit pas être appelé"))
    result = classify_document(store, uuid4())
    assert result.status == "insufficient_content"
    assert result.document_id is None and result.title == "" and result.reference == ""
    assert result.primary_category is None and result.secondary_categories == []
    assert result.message == MESSAGE_INSUFFICIENT and result.evidence == []
    assert (result.passages_selected, result.passages_used) == (0, 0)
    assert calls == []


def test_no_passage_means_no_model_call(fake_model):
    calls = fake_model(lambda payload, system: pytest.fail("le modèle ne doit pas être appelé"))
    result = classify_passages([])
    assert result == ClassificationResult(
        "insufficient_content", None, [], None, MESSAGE_INSUFFICIENT, [], [],
        passages_selected=0, passages_used=0,
    )
    assert calls == []


@pytest.mark.parametrize("payload", [
    {"status": "classified", "primary_category": None, "secondary_categories": [],
     "evidence_ids": [1], "justification": "Résumé."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [], "justification": "Résumé."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [99], "justification": "Résumé."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [True], "justification": "Résumé."},
    {"status": "classified", "primary_category": "cardiology", "secondary_categories": [],
     "evidence_ids": [1], "justification": "Résumé."},
    {"status": "uncertain", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [1], "justification": "Résumé."},
    {"status": "uncertain", "primary_category": None, "secondary_categories": ["suivi"],
     "evidence_ids": [1], "justification": "Résumé."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [1], "justification": "Voir [1]."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [1], "justification": "Voir https://exemple.test."},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [1], "justification": "   "},
    {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
     "evidence_ids": [1], "justification": "Résumé.", "extra": "interdit"},
])
def test_invalid_model_response_is_rejected(store, fake_model, payload):
    fake_model(lambda p, s: reply(payload))
    with pytest.raises(OllamaDiagnosticError) as error:
        classify_document(store, VERSION_ID)
    assert error.value.code == "ollama_invalid_response"


def test_invalid_json_is_rejected(fake_model):
    fake_model(lambda payload, system: "ceci n'est pas du json")
    with pytest.raises(OllamaDiagnosticError) as error:
        classify_passages([SourcePassage("p1", "Texte.", {"page": 1})])
    assert error.value.code == "ollama_invalid_response"


def test_long_document_uses_representative_passages_and_reports_limit(tmp_path, fake_model):
    index = PassageStore(tmp_path / "chroma", "hash")
    version_id = uuid4()
    records = [record(version_id, rank, f"Passage {rank}.") for rank in range(20)]
    index.upsert_version(version_id, records, [[1.0, 0.0]] * len(records))
    calls = fake_model(lambda payload, system: reply(classified(evidence=[1])))

    result = classify_document(index, version_id)
    assert result.status == "classified"
    assert result.passages_selected == 20 and result.passages_used == MAX_PASSAGES
    assert any(f"{MAX_PASSAGES} passages représentatifs sur 20" in limit for limit in result.limits)
    sent = calls[0][0]["passages"]
    assert len(sent) == MAX_PASSAGES
    assert sent[0]["texte"] == "Passage 0." and sent[-1]["texte"] == "Passage 19."
    assert result.evidence[0].passage_id == f"{version_id}:0"


def words_text(label: str, length: int) -> str:
    """Texte d'exactement `length` caractères ou moins, fait de mots entiers séparés par des espaces."""
    words = [label]
    vocabulary = ("tension", "artérielle", "mesure", "au", "repos", "suivi", "régulier", "du", "patient")
    while len(" ".join(words)) < length:
        words.append(vocabulary[len(words) % len(vocabulary)])
    return " ".join(words)[:length].rsplit(" ", 1)[0]


def test_realistic_long_document_sends_excerpts_spread_over_the_document(fake_model):
    passages = [
        SourcePassage(f"p{index}", words_text(f"passage{index}", 4000), {"page": index + 1})
        for index in range(34)
    ]
    assert all(3900 < len(p.text) <= 4000 for p in passages)
    calls = fake_model(lambda payload, system: reply(classified(evidence=[1, MAX_PASSAGES])))

    result = classify_passages(passages)
    sent = calls[0][0]["passages"]
    assert len(sent) == MAX_PASSAGES
    assert result.passages_selected == 34 and result.passages_used == MAX_PASSAGES
    assert sum(len(item["texte"]) for item in sent) <= MAX_CHARS
    # Premier et dernier passages inclus, preuves rattachées aux passages d'origine
    assert [e.passage_id for e in result.evidence] == ["p0", "p33"]
    assert [e.reference for e in result.evidence] == [{"page": 1}, {"page": 34}]
    originals = {p.text.split(" ", 1)[0]: p.text for p in passages}
    for item in sent:
        original = originals[item["texte"].split(" ", 1)[0]]
        assert original.startswith(item["texte"])
        assert len(item["texte"]) < len(original) and original[len(item["texte"])] == " "
    assert any("extraits de 12 passages représentatifs sur 34" in limit for limit in result.limits)


def test_short_passages_are_not_cut_and_report_no_limit(fake_model):
    passages = [SourcePassage(f"p{index}", f"Passage court {index}.", {"page": index + 1}) for index in range(3)]
    calls = fake_model(lambda payload, system: reply(classified(evidence=[1])))

    result = classify_passages(passages)
    assert [item["texte"] for item in calls[0][0]["passages"]] == [p.text for p in passages]
    assert result.limits == []
    assert result.passages_selected == 3 and result.passages_used == 3


def test_model_failure_propagates_without_classification(store, fake_model):
    def script(payload, system):
        raise OllamaDiagnosticError("ollama_unavailable")

    fake_model(script)
    with pytest.raises(OllamaDiagnosticError) as error:
        classify_document(store, VERSION_ID)
    assert error.value.code == "ollama_unavailable"


def test_categories_match_t04_codes_in_order():
    assert CATEGORIES == (
        "definition_mesure", "facteurs_risque", "hygiene_vie",
        "traitements", "complications", "suivi",
    )


def test_result_never_carries_a_medical_validation_status(store, fake_model):
    fake_model(lambda payload, system: reply(classified()))
    result = classify_document(store, VERSION_ID)
    assert result.status == "classified"
    assert not hasattr(result, "validation_status")
    assert not hasattr(result, "medical_validation")
