"""A3 : règles nouvelles des réponses, des résumés et des classements, avec un modèle simulé."""

import json
import re
from pathlib import Path

import pytest

from ai_service import classify, rag, summarize
from ai_service.ollama import GENERATION_OPTIONS, OllamaDiagnosticError
from ai_service.output_checks import MAX_TEXT_CHARS, output_schema
from ai_service.rag import MAX_ANSWER_DISTANCE, MAX_SURE_DISTANCE, answer_question
from ai_service.sampling import representative_indices
from ai_service.search import MAX_DISTANCE, SearchHit, SearchResult
from ai_service.summarize import SourcePassage, summarize_passages
from business.clarity import needs_clarification
from business.domain import mentions_domain
from business.language import is_english
from business.safety import normalized
from scripts.mesurer_latence import QUESTIONS

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Quel est le seuil de l'hypertension artérielle ?"
TEXTS = ["Le seuil est de 140/90 mmHg.", "Le repos dure 5 minutes."]


@pytest.fixture
def model(monkeypatch):
    """Remplace generate dans les trois services ; `script` reçoit les données transmises."""
    calls = []

    def install(script):
        def fake_generate(base_url, name, prompt, *, options, system=None, output_format=None):
            payload = json.loads(prompt)
            calls.append({"payload": payload, "options": options, "schema": output_format, "system": system})
            return json.dumps(script(payload), ensure_ascii=False)

        for service in (rag, summarize, classify):
            monkeypatch.setattr(service, "generate", fake_generate)
        return calls

    return install


def found(*distances, texts=TEXTS):
    return SearchResult("ok", [
        SearchHit(f"p{n}", text, distance, f"ref{n}") for n, (distance, text) in enumerate(zip(distances, texts), start=1)
    ])


def answered(*segments):
    return {"status": "answered", "segments": [{"text": text, "source_ids": ids} for text, ids in segments]}


def summarized(*segments):
    return {**answered(*segments), "status": "summarized"}


def classified(justification="Le document porte sur la mesure."):
    return {"status": "classified", "primary_category": "definition_mesure", "secondary_categories": [],
            "evidence_ids": [1], "justification": justification}


def refused(call):
    with pytest.raises(OllamaDiagnosticError) as error:
        call()
    assert error.value.code == "ollama_invalid_response"
    return error.value.reason


# --- Règles communes ------------------------------------------------------------------------

def test_les_options_de_repetition_sont_fixees_dans_les_trois_services(model):
    calls = model(lambda payload: answered(("Le seuil est de 140/90 mmHg.", [1])))
    answer_question(QUESTION, found(0.3))
    model(lambda payload: {"status": "summarized", "segments": [{"text": "Le seuil.", "source_ids": [1]}]})
    summarize_passages([SourcePassage("p1", TEXTS[0], None)])
    model(lambda payload: classified())
    classify.classify_passages([SourcePassage("p1", TEXTS[0], None)])
    assert [call["options"]["num_predict"] for call in calls] == [1024, 1024, 512]
    for call in calls:
        assert call["options"]["repeat_penalty"] == GENERATION_OPTIONS["repeat_penalty"] > 1
        assert call["options"]["repeat_last_n"] == 256


NUMBER, MARKER = "Le seuil est de 150 mmHg.", "Voir la source [1]."
TRUNCATED, FOREIGN = "a" * MAX_TEXT_CHARS + ".", "高血压是一种慢性病。"
GOOD = "Le seuil est de 140/90 mmHg."


@pytest.mark.parametrize(("schema", "id_field", "forms"), [
    (rag.GeneratedAnswer, "source_ids", rag.FORMS),
    (summarize.GeneratedSummary, "source_ids", summarize.FORMS),
    (summarize.GeneratedPartialSummary, "source_ids", summarize.FORMS),
    (classify.GeneratedClassification, "evidence_ids", classify.FORMS),
])
def test_tout_texte_libre_envoye_a_ollama_a_un_motif_borne(schema, id_field, forms):
    texts = []

    def visit(node):
        if isinstance(node, dict):
            if node.get("type") == "string" and "enum" not in node:
                texts.append(node)
            node = list(node.values())
        for child in node if isinstance(node, list) else ():
            visit(child)

    visit(output_schema(schema, id_field, [1], forms))
    assert texts
    for field in texts:
        # llama.cpp ignore maxLength en présence d'un motif : la borne doit être dans le motif.
        assert "maxLength" not in field and "{1,300}" in field["pattern"]
        assert re.search(field["pattern"], "a" * 300 + ".") and not re.search(field["pattern"], "a" * 301 + ".")


@pytest.mark.parametrize(("text", "reason"), [
    (NUMBER, "nombre_absent"), (TRUNCATED, "texte_tronque"), (FOREIGN, "langue_inattendue"),
    ("血圧を測ります", "langue_inattendue"), ("혈압 측정", "langue_inattendue"),
    ("Tension 高 au repos.", "langue_inattendue"), (MARKER, "marqueur_interdit"),
])
def test_une_phrase_non_verifiable_est_retiree_et_les_autres_gardees(model, caplog, text, reason):
    caplog.set_level("INFO", logger="ai_service.ollama")
    model(lambda payload: answered((text, [1]), (GOOD, [1])))
    result = answer_question(QUESTION, found(0.3))
    assert (result.status, result.answer) == ("answered", f"{GOOD} [1]")
    assert result.message == "Une phrase non vérifiable a été retirée de cette réponse."
    model(lambda payload: summarized((text, [1]), (GOOD, [1])))
    summary = summarize_passages([SourcePassage("p1", TEXTS[0], None)])
    assert summary.summary == f"{GOOD} [1]"
    assert summary.limits == ["Une phrase non vérifiable a été retirée pendant la rédaction de ce résumé."]
    # La justification d'un classement est unique : elle reste refusée. Ses nombres ne sont pas contrôlés.
    if reason != "nombre_absent":
        model(lambda payload: classified(text))
        assert refused(lambda: classify.classify_passages([SourcePassage("p1", TEXTS[0], None)])) == reason
    calls = [record.model_call for record in caplog.records]
    assert [call["removal_reasons"] for call in calls[:2]] == [{reason: 1}] * 2
    assert text not in caplog.text


def test_un_texte_de_300_caracteres_ponctuation_comprise_est_complet(model):
    model(lambda payload: answered(("a" * (MAX_TEXT_CHARS - 1) + ".", [1])))
    assert answer_question(QUESTION, found(0.3)).status == "answered"


def test_plusieurs_phrases_retirees(model):
    model(lambda payload: answered((NUMBER, [1]), (GOOD, [1]), (MARKER, [1])))
    assert answer_question(QUESTION, found(0.3)).message == (
        "2 phrases non vérifiables ont été retirées de cette réponse."
    )


def test_sans_phrase_restante_la_reponse_et_le_resume_s_abstiennent(model):
    model(lambda payload: answered((NUMBER, [1])))
    result = answer_question(QUESTION, found(0.3))
    # Depuis T21, une question du domaine garde les passages les plus proches.
    assert (result.status, result.answer) == ("insufficient_evidence", None)
    assert [citation.passage_id for citation in result.citations] == ["p1"]
    assert result.message == rag.CLOSEST_PASSAGES_MESSAGE
    model(lambda payload: summarized((NUMBER, [1])))
    summary = summarize_passages([SourcePassage("p1", TEXTS[0], None)])
    assert (summary.status, summary.summary, summary.citations) == ("insufficient_content", None, [])
    assert summary.limits == [
        "Passages non résumés : passage 1.",
        "Une phrase non vérifiable a été retirée pendant la rédaction de ce résumé.",
    ]


@pytest.mark.parametrize(("bad", "source", "reason"), [
    ("Vous devez arrêter ce traitement.", 1, "garde_fou"),
    # Le garde-fou s'applique aussi à une phrase qui serait retirée pour une autre raison.
    ("Vous devez arrêter ce traitement [1].", 1, "garde_fou"),
    ("Vous devez arrêter ce traitement " + "a" * MAX_TEXT_CHARS + ".", 1, "garde_fou"),
    (NUMBER, 9, "source_inconnue"),
])
def test_le_garde_fou_et_une_source_inconnue_refusent_toute_la_sortie(model, bad, source, reason):
    model(lambda payload: answered((GOOD, [1]), (bad, [source])))
    assert refused(lambda: answer_question(QUESTION, found(0.3))) == reason
    model(lambda payload: summarized((GOOD, [1]), (bad, [source])))
    assert refused(lambda: summarize_passages([SourcePassage("p1", TEXTS[0], None)])) == reason


def test_un_groupe_sans_phrase_restante_est_signale_dans_un_long_resume(model, monkeypatch):
    monkeypatch.setattr(summarize, "MAX_GROUP_PASSAGES", 1)

    def script(payload):
        if "passages" in payload:
            [item] = payload["passages"]
            return summarized((item["texte"] if item["texte"] == "Un." else NUMBER, [1]))
        return summarized(("Un.", [1]), (MARKER, [1]))

    model(script)
    result = summarize_passages([SourcePassage("p1", "Un.", None), SourcePassage("p2", "Deux.", None)])
    assert result.summary == "Un. [1]"
    assert "Passages non résumés : passage 2." in result.limits
    assert result.limits[-1] == "2 phrases non vérifiables ont été retirées pendant la rédaction de ce résumé."


@pytest.mark.parametrize("text", ["Œdème : ≥ 140 mmHg, « seuil » – β-bloquants, 5 µg…", "Blood pressure is high."])
def test_les_signes_courants_restent_acceptes(model, text):
    model(lambda payload: answered((text, [1])))
    assert answer_question(QUESTION, found(0.3, texts=[text])).status == "answered"


def test_les_segments_identiques_sont_retires_avec_l_union_de_leurs_sources(model):
    model(lambda payload: answered(("Premier.", [2]), ("Second.", [1]), ("Premier.", [1, 2])))
    result = answer_question(QUESTION, found(0.3, 0.4))
    assert result.answer == "Premier. [1] [2]\n\nSecond. [2]"
    assert [citation.passage_id for citation in result.citations] == ["p2", "p1"]


# --- Réponses -------------------------------------------------------------------------------

def test_le_schema_n_autorise_que_les_sources_transmises(model):
    calls = model(lambda payload: answered(("Le seuil est de 140/90 mmHg.", [1])))
    answer_question(QUESTION, found(0.3, 0.4))
    definition = calls[0]["schema"]["$defs"]["GeneratedSegment"]["properties"]
    assert definition["source_ids"]["items"] == {"type": "integer", "enum": [1, 2]}


@pytest.mark.parametrize(("text", "accepted"), [
    ("Le seuil est de 140/90 mmHg.", True),
    ("Le sel se limite à 1.5 g par jour.", True),
    ("Une. Deux.", False),
    ("Une phrase.1 Une autre avec un faux numéro de note.", False),
    ("Une phrase sans fin", False),
    ("Une ligne.\nUne autre.", False),
    ('Un texte avec "guillemets".', False),
])
def test_un_texte_libre_fait_une_seule_phrase(model, text, accepted):
    calls = model(lambda payload: answered(("Le seuil est de 140/90 mmHg.", [1])))
    answer_question(QUESTION, found(0.3))
    pattern = calls[0]["schema"]["$defs"]["GeneratedSegment"]["properties"]["text"]["pattern"]
    assert bool(re.search(pattern, text)) is accepted


def test_le_schema_a_une_forme_par_statut(model):
    calls = model(lambda payload: answered(("Le seuil est de 140/90 mmHg.", [1])))
    answer_question(QUESTION, found(0.3))
    forms = [form["properties"] for form in calls[0]["schema"]["anyOf"]]
    # Une réponse ne peut pas être annoncée sans segment, ni une abstention avec un segment.
    assert [form["status"]["enum"] for form in forms] == [
        ["answered"], ["insufficient_evidence", "clarification_required"],
    ]
    assert (forms[0]["segments"]["minItems"], forms[0]["segments"]["maxItems"]) == (1, 5)
    assert forms[1]["segments"]["maxItems"] == 0


def test_un_nombre_absent_des_passages_cites_est_retire(model):
    model(lambda payload: answered(("Le repos dure 5 minutes.", [1])))  # 5 n'est que dans le passage 2
    assert answer_question(QUESTION, found(0.3, 0.4)).status == "insufficient_evidence"
    model(lambda payload: answered(("Le repos dure 5 minutes.", [2])))
    assert answer_question(QUESTION, found(0.3, 0.4)).status == "answered"


def test_un_nombre_de_la_question_est_accepte(model):
    model(lambda payload: answered(("À 80 ans, le seuil est de 140/90 mmHg.", [1])))
    assert answer_question("Quel seuil d'hypertension à 80 ans ?", found(0.3)).status == "answered"


def test_abstention_sans_appel_quand_le_meilleur_passage_est_trop_loin(model):
    calls = model(lambda payload: answered(("Le seuil.", [1])))
    assert MAX_DISTANCE == 0.65 and MAX_ANSWER_DISTANCE < MAX_DISTANCE
    result = answer_question(QUESTION, found(MAX_ANSWER_DISTANCE + 0.001))
    assert (result.status, result.answer) == ("insufficient_evidence", None)
    assert result.message == rag.CLOSEST_PASSAGES_MESSAGE and calls == []
    # Seul le meilleur passage compte.
    assert answer_question(QUESTION, found(MAX_ANSWER_DISTANCE, MAX_DISTANCE)).status == "answered"
    assert len(calls) == 1


def test_une_distance_incertaine_demande_un_mot_du_domaine(model):
    calls = model(lambda payload: answered(("Le seuil.", [1])))
    other = "Quel est le traitement de la goutte ?"
    assert MAX_SURE_DISTANCE == 0.45 and MAX_ANSWER_DISTANCE == 0.53
    result = answer_question(other, found(MAX_SURE_DISTANCE + 0.001))
    assert (result.status, result.message) == ("insufficient_evidence", rag.MESSAGES["insufficient_evidence"])
    assert calls == []
    assert answer_question(other, found(MAX_SURE_DISTANCE)).status == "answered"
    assert answer_question(QUESTION, found(MAX_ANSWER_DISTANCE)).status == "answered"


@pytest.mark.parametrize(("question", "expected"), [
    ("Que mange-t-on avec trop de sel ?", True), ("Rôle des IEC", True), ("How to measure blood pressure?", True),
    ("Quelle est la PRESSION ARTÉRIELLE normale ?", True), ("Quel tensiomètre choisir ?", True),
    ("Comment soigner la selle turcique ?", False), ("Quel est le traitement du diabète ?", False),
    ("Quels sont les symptômes de la grippe ?", False), ("What is asthma?", False),
])
def test_les_mots_du_domaine_sont_des_mots_entiers(question, expected):
    assert mentions_domain(question) is expected
    assert mentions_domain(without_accents(question)) is expected


def test_les_deux_seuils_sur_le_jeu_de_reglage():
    """Distances mesurées avec l'index réel (data/evaluation/reglage_a3_distances.json)."""
    measured = json.loads((ROOT / "data/evaluation/reglage_a3_distances.json").read_text(encoding="utf-8"))
    texts = {case["id"]: case["question"] for kind in ("questions_corpus", "questions_hors_corpus")
             for case in TUNING[kind]}
    rejected = {
        row["id"] for row in measured["questions"]
        if row["distance"] is None or rag._too_far(texts[row["id"]], row["distance"])
    }
    assert rejected == {f"RH{number:02}" for number in range(1, 21)}


@pytest.mark.parametrize(("question", "english"), [
    ("What is hypertension?", True), ("How should I measure blood pressure at home?", True),
    ("Define masked hypertension", True), ("Qu'est-ce que l'hypertension ?", False),
    ("Que signifie « white coat hypertension » ?", False), ("Sel et hypertension", False),
    ("hypertension", False), ("Quel est le rôle du DASH for adults ?", False),
])
def test_la_langue_attendue_est_le_francais_sauf_question_en_anglais(model, question, english):
    assert is_english(question) is english
    if not needs_clarification(question):
        calls = model(lambda payload: answered(("Le seuil.", [1])))
        answer_question(question, found(0.3))
        assert list(calls[-1]["payload"]) == ["passages", "question", "consigne"]
        assert calls[-1]["payload"]["consigne"].startswith("Answer in English" if english else "Réponds en français")


def test_une_question_vague_demande_une_precision_sans_appel(model):
    calls = model(lambda payload: answered(("Le seuil.", [1])))
    for search in (found(0.3), SearchResult("no_results", [])):
        result = answer_question("Et le sel ?", search)
        assert (result.status, result.answer, result.citations) == ("clarification_required", None, [])
        assert result.message == "Pouvez-vous préciser votre question documentaire ?"
    assert calls == []


def without_accents(text: str) -> str:
    return normalized(text)


TUNING = json.loads((ROOT / "data/evaluation/jeu_reglage_a3.json").read_text(encoding="utf-8"))
CLEAR = [
    "Qu'est-ce que l'hypertension ?", "Qu’est-ce que l’hypertension ?", "What is hypertension?",
    "Comment mesurer correctement la tension artérielle ?",
    "Quels documents abordent le suivi de l'hypertension ?",
    *QUESTIONS,
    *(case["question"] for kind in ("questions_corpus", "questions_hors_corpus", "questions_courtes_claires")
      for case in TUNING[kind]),
]
VAGUE = [
    "Qu'est-ce que c'est ?", "C'est quoi ?", "Pouvez-vous m'expliquer ?", "Help", "???",
    *(case["question"] for case in TUNING["questions_vagues"]),
]


@pytest.mark.parametrize("question", CLEAR)
def test_les_questions_claires_sont_acceptees_avec_et_sans_accents(question):
    assert not needs_clarification(question)
    assert not needs_clarification(without_accents(question))


@pytest.mark.parametrize("question", VAGUE)
def test_les_questions_vagues_sont_reconnues_avec_et_sans_accents(question):
    assert needs_clarification(question)
    assert needs_clarification(without_accents(question))


def test_les_questions_de_l_interface_sont_acceptees():
    script = (ROOT / "frontend/web/app.js").read_text(encoding="utf-8")
    block = script[script.index('["Qu\'est-ce que l\'hypertension ?"'):][:600]
    questions = [text for text in re.findall(r"""(?:"([^"]+\?)"|'([^']+\?)')""", block)]
    questions = [double or single for double, single in questions]
    assert len(questions) == 8
    assert [question for question in questions if needs_clarification(question)] == []
    # Sans mot du domaine, une question ne passe que si un passage est proche. Distances mesurées avec
    # l'index réel : 0,39 et 0,41.
    assert [question for question in [*questions, *QUESTIONS, *CLEAR[:5]] if not mentions_domain(question)] == [
        "Quels facteurs de risque ?", "Quels sont les principaux facteurs de risque ?",
    ]


# --- Résumés --------------------------------------------------------------------------------

@pytest.mark.parametrize("total", [1, 11, 12, 13, 40, 481])
def test_les_passages_representatifs_couvrent_tout_le_document(total):
    indices = representative_indices(total, 12)
    assert len(indices) == len(set(indices)) == min(total, 12)
    assert indices == sorted(indices) and (indices[0], indices[-1]) == (0, total - 1)


def test_un_long_document_demande_sept_appels(model):
    def script(payload):
        if "passages" in payload:
            return {"status": "summarized", "segments": [
                {"text": f"Idée {item['texte'].split()[0]}.", "source_ids": [item["id"]]} for item in payload["passages"]
            ]}
        return {"status": "summarized", "segments": [
            {"text": item["texte"], "source_ids": [item["id"]]} for item in payload["resumes_partiels"][::2]
        ]}

    calls = model(script)
    result = summarize_passages([SourcePassage(f"p{n}", f"{n} " + "x" * 3900, None) for n in range(1, 41)])
    assert len(calls) == 7 and len(calls[-1]["payload"]["resumes_partiels"]) == 12
    assert [call["schema"]["anyOf"][0]["properties"]["segments"]["maxItems"] for call in calls] == [2] * 6 + [6]
    assert result.status == "summarized" and result.passages_used == 12
    assert result.limits[0] == "Résumé appuyé sur 12 passages représentatifs sur 40."
    assert result.citations[0].passage_id == "p1"


def test_un_document_court_garde_un_seul_appel_a_six_segments(model):
    calls = model(lambda payload: {"status": "summarized", "segments": [{"text": "Le seuil.", "source_ids": [1]}]})
    result = summarize_passages([SourcePassage(f"p{n}", text, None) for n, text in enumerate(TEXTS, start=1)])
    assert len(calls) == 1 and result.limits == []
    assert calls[0]["schema"]["anyOf"][0]["properties"]["segments"]["maxItems"] == 6


def test_les_segments_identiques_de_deux_groupes_sont_fusionnes_avant_la_synthese(model, monkeypatch):
    monkeypatch.setattr(summarize, "MAX_GROUP_PASSAGES", 1)

    def script(payload):
        items = next(iter(payload.values()))
        assert list(payload)[1:] == ["consigne"] and payload["consigne"] == "Réponds en français."
        return {"status": "summarized", "segments": [{"text": "Même idée.", "source_ids": [items[0]["id"]]}]}

    calls = model(script)
    result = summarize_passages([SourcePassage("p1", "Un.", None), SourcePassage("p2", "Deux.", None)])
    assert len(calls[-1]["payload"]["resumes_partiels"]) == 1
    assert result.summary == "Même idée. [1] [2]"
