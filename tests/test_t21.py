"""T21 : cache des résultats, réponses vides, passages en français et comptes de démonstration."""

import re
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from ai_service import rag
from ai_service.ollama import OllamaDiagnosticError
from ai_service.output_checks import checked_text
from ai_service.rag import answer_question
from ai_service.search import SearchHit, SearchResult
from backend.services import answer_cache
from backend.auth.create_user import AccountAlreadyExists
from backend.services.chat import ask
from scripts import comptes_demo
from tests.test_a3_quality import answered, found, model  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
QUESTION = "Comment bien mesurer sa tension à la maison ?"


@pytest.fixture(autouse=True)
def empty_cache():
    answer_cache.clear()
    yield
    answer_cache.clear()


# --- Cache ----------------------------------------------------------------------------------

@pytest.fixture
def corpus(monkeypatch):
    """État du corpus modifiable, sans base ni index."""
    state = SimpleNamespace(value="481:v1")
    monkeypatch.setattr(answer_cache, "corpus_state", lambda session: state.value)
    return state


def test_une_question_deja_posee_ne_rappelle_pas_le_modele(corpus):
    calls = []
    results = [answer_cache.cached(None, ("question", answer_cache.question_key(text)), lambda: calls.append(1) or "ok")
               for text in (QUESTION, "comment bien mesurer sa tension a la maison", f"  {QUESTION.upper()} ")]
    assert results == ["ok"] * 3 and len(calls) == 1


def test_deux_questions_differentes_ont_deux_cles():
    keys = {answer_cache.question_key(text) for text in ("Seuil 140/90 ?", "Seuil 135/85 ?", "Seuil 14090 ?")}
    assert len(keys) == 3


def test_un_document_valide_ou_retire_ecarte_les_anciens_resultats(corpus):
    calls = []
    compute = lambda: calls.append(1) or len(calls)  # noqa: E731
    assert answer_cache.cached(None, ("question", "q"), compute) == 1
    corpus.value = "483:v1,v2"
    assert answer_cache.cached(None, ("question", "q"), compute) == 2


def test_un_corpus_modifie_pendant_le_calcul_n_est_pas_garde(corpus):
    def compute():
        corpus.value = "autre"
        return "ancien"

    answer_cache.cached(None, ("question", "q"), compute)
    corpus.value = "481:v1"
    assert answer_cache.cached(None, ("question", "q"), lambda: "nouveau") == "nouveau"


def test_un_etat_illisible_ou_une_erreur_n_entrent_pas_dans_le_cache(corpus):
    def fail():
        raise OllamaDiagnosticError("ollama_timeout")

    with pytest.raises(OllamaDiagnosticError):
        answer_cache.cached(None, ("question", "q"), fail)
    assert answer_cache.cached(None, ("question", "q"), lambda: "ok") == "ok"
    corpus.value = None
    assert answer_cache.cached(None, ("question", "q"), lambda: "sans cache") == "sans cache"


def test_le_cache_est_borne_et_ne_contient_aucun_texte(corpus, monkeypatch):
    monkeypatch.setattr(answer_cache, "MAX_ENTRIES", 2)
    for number in range(4):
        answer_cache.cached(None, ("question", f"texte secret {number}"), lambda: "ok")
    assert len(answer_cache._entries) == 2
    assert "secret" not in str(list(answer_cache._entries))


def test_le_chat_utilise_le_cache(corpus, monkeypatch, model):  # noqa: F811
    calls = model(lambda payload: answered(("Le repos dure 5 minutes.", [2])))
    result = found(0.3, 0.3)
    reference = SimpleNamespace(version_id=uuid4())
    result = type(result)("ok", [type(hit)(hit.passage_id, hit.text, hit.distance, reference) for hit in result.passages])
    monkeypatch.setattr("backend.services.chat.retrieve_eligible", lambda *a, **k: result)
    session = SimpleNamespace(rollback=lambda: None)
    first, second = ask(QUESTION, search_session=session), ask(QUESTION, search_session=session)
    assert first == second and first.status == "answered" and len(calls) == 1
    assert first.interaction_id is None  # chaque compte garde ensuite sa propre trace


# --- Réponses vides -------------------------------------------------------------------------

@pytest.mark.parametrize(("raw", "expected"), [
    ("Suivez ces étapes : 1.1 Positionnez-vous au calme.", "Suivez ces étapes : Positionnez-vous au calme."),
    ("1.2 Placez le bras au niveau du cœur.", "Placez le bras au niveau du cœur."),
    ("3) Écrivez la valeur.", "Écrivez la valeur."), ("• Restez assis.", "Restez assis."),
    ("Trois classes sont citées : 1.1.", "Trois classes sont citées."),
    ("Le seuil est : 140 mmHg.", "Le seuil est : 140 mmHg."),
    ("5 minutes de repos suffisent.", "5 minutes de repos suffisent."),
    ("Le seuil est de 140/90 mmHg.", "Le seuil est de 140/90 mmHg."),
])
def test_les_numeros_d_etape_sont_retires_sans_toucher_aux_donnees(raw, expected):
    assert checked_text(raw) == expected


def test_une_reponse_en_etapes_numerotees_n_est_plus_supprimee(model):  # noqa: F811
    model(lambda payload: answered(("1.1 Restez au repos 5 minutes.", [2]), ("1.2 Placez le bras.", [2])))
    result = answer_question(QUESTION, found(0.3, 0.3))
    assert (result.status, result.message) == ("answered", None)
    assert result.answer == "Restez au repos 5 minutes. [1]\n\nPlacez le bras. [1]"


def test_l_abstention_du_modele_montre_les_passages_du_domaine(model):  # noqa: F811
    model(lambda payload: {"status": "insufficient_evidence", "segments": []})
    result = answer_question(QUESTION, found(0.3, 0.4))
    assert (result.status, result.answer) == ("insufficient_evidence", None)
    assert [(c.number, c.passage_id) for c in result.citations] == [(1, "p1"), (2, "p2")]


def test_une_question_hors_sujet_reste_sans_passage(model):  # noqa: F811
    calls = model(lambda payload: {"status": "insufficient_evidence", "segments": []})
    for distance in (0.4, 0.6):
        result = answer_question("Quels sont les symptômes de la grippe saisonnière ?", found(distance))
        assert (result.message, result.citations) == (rag.MESSAGES["insufficient_evidence"], [])
    assert len(calls) == 1


# --- Passages en français -------------------------------------------------------------------

def hits(*rows):
    return SearchResult("ok", [SearchHit(f"p{n}", f"Texte {n}.", distance, None, language)
                               for n, (distance, language) in enumerate(rows, start=1)])


@pytest.mark.parametrize(("question", "rows", "expected"), [
    (QUESTION, [(0.30, "en"), (0.32, "en"), (0.33, "fr"), (0.35, "fr"), (0.36, "fr")], ["p3", "p4"]),
    (QUESTION, [(0.30, "en"), (0.32, "en"), (0.36, "fr"), (0.42, "en"), (0.43, "en")], ["p1", "p2", "p3", "p4"]),
    (QUESTION, [(0.43, "en"), (0.47, "fr")], ["p2"]),
    (QUESTION, [(0.50, "en"), (0.54, "fr")], ["p1", "p2"]),
    (QUESTION, [(0.30, "fr")] * 5, ["p1", "p2"]),
    ("How to measure blood pressure at home?", [(0.30, "en"), (0.31, "fr")], ["p1", "p2"]),
])
def test_les_passages_en_francais_passent_d_abord(question, rows, expected):
    assert [hit.passage_id for hit in rag._context(question, hits(*rows).passages)] == expected


# --- Comptes et Docker ----------------------------------------------------------------------

def test_comptes_de_demonstration(monkeypatch, capsys):
    created = []

    def create(*, session, email, role, password):
        if created and email.startswith("admin"):
            raise AccountAlreadyExists("présent")
        created.append((email, role))
        return SimpleNamespace(email=email, role=role)

    monkeypatch.setattr(comptes_demo, "load_dotenv", lambda path: None)
    monkeypatch.setattr(comptes_demo, "create_account", create)
    monkeypatch.setattr(comptes_demo, "make_session_factory", lambda: lambda: nullcontext(object()))
    monkeypatch.setattr(comptes_demo, "database_url", lambda: SimpleNamespace(host="localhost"))
    for name in ("DEMO_LECTEUR_EMAIL", "DEMO_ADMIN_EMAIL", "DEMO_MOT_DE_PASSE"):
        monkeypatch.delenv(name, raising=False)
    assert comptes_demo.main() == 0 and created == []
    monkeypatch.setenv("DEMO_LECTEUR_EMAIL", "lecteur@sante.test")
    monkeypatch.setenv("DEMO_ADMIN_EMAIL", "admin@sante.test")
    monkeypatch.setenv("DEMO_MOT_DE_PASSE", "secret-de-test")
    assert comptes_demo.main() == 0 and created == [("lecteur@sante.test", "user")]
    assert "secret-de-test" not in capsys.readouterr().out
    monkeypatch.setattr(comptes_demo, "database_url", lambda: SimpleNamespace(host="exemple.org"))
    assert comptes_demo.main() == 1


def test_docker_n_ouvre_que_l_interface_sur_cet_ordinateur():
    text = (ROOT / "docker-compose.app.yml").read_text(encoding="utf-8")
    assert re.findall(r'^\s+- "([^"]*:\d+)"$', text, re.MULTILINE) == ["127.0.0.1:${APP_PORT:-8000}:8000"]
    assert text.count('network_mode: "service:postgres"') == 2
