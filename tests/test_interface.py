"""Interface web dans un vrai navigateur, avec une API simulée (T20). Ignoré sans Playwright."""

import json
import os
import os
import re
import threading
import time

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright n'est pas installé")
expect = sync_api.expect
uvicorn = pytest.importorskip("uvicorn")

from backend.main import app  # noqa: E402

PDF = b"%PDF-1.4\n%%EOF\n"
AVERTISSEMENT = "Information à but éducatif."


def document(version_id, titre, status="validated", **autres):
    return {
        "document_id": f"doc-{version_id}", "version_id": version_id, "reference": f"REF_{version_id}",
        "title": titre, "source": "Organisme fictif", "source_url": None, "publication_date": "2020-01-01",
        "language": "fr", "category": "definition_mesure", "status": status, "version_number": 1,
        "page_count": 12, "created_at": "2026-12-24T09:00:00+00:00", "validated_at": None, **autres,
    }


def citation(numero=1, **autres):
    return {
        "number": numero, "passage_id": f"p{numero}", "document_id": "d", "version_id": f"version-{numero}",
        "reference": "REF_TECHNIQUE", "title": f"Document {numero}", "source": "Organisme fictif", "source_url": "",
        "page_start": numero + 1, "page_end": numero + 1, "excerpt": f"Extrait fictif {numero}.",
        "pdf_url": "/api/v1/documents/versions/v/pdf", **autres,
    }


def reponse(**autres):
    return {
        "status": "answered", "answer": "Réponse documentaire. [1] Suite. [2]", "message": None,
        "citations": [citation(1), citation(2)], "prompt_version": "rag-v3", "disclaimer": AVERTISSEMENT,
        "interaction_id": None, **autres,
    }


def erreur(statut, code, message):
    return statut, {"detail": {"code": code, "message": message}}


class ApiSimulee:
    """Répond aux appels de la page et garde ceux qu'elle a envoyés."""

    def __init__(self, page):
        self.role, self.catalogue, self.appels, self.reponses = "user", [], [], {}
        self.en_attente, self.retenir = [], set()
        page.context.route("**/api/**", self._traiter)

    def _traiter(self, route):
        requete = route.request
        chemin = requete.url.split("/api/v1", 1)[1]
        try:
            corps = requete.post_data_json
        except Exception:  # corps multipart
            corps = requete.post_data_buffer
        self.appels.append((requete.method, chemin, corps, requete.headers.get("authorization")))
        if chemin in self.retenir:
            self.en_attente.append(route)
            return
        self.repondre(route, chemin)

    def repondre(self, route, chemin):
        valeur = self.reponses.get(chemin)
        if callable(valeur):
            valeur = valeur()
        if valeur == "coupure":
            route.abort()
            return
        if valeur is None:
            valeur = {
                "/auth/login": {"access_token": "jeton-de-test", "token_type": "bearer", "expires_in": 3600, "role": self.role},
                "/auth/me": {"id": "identite", "email": "personne@example.invalid", "role": self.role},
                "/documents": self.catalogue, "/history": [],
            }.get(chemin)
        if valeur is None and chemin.endswith("/pdf"):
            route.fulfill(status=200, body=PDF, content_type="application/pdf")
            return
        assert valeur is not None, f"appel non prévu : {chemin}"
        statut, corps = valeur if isinstance(valeur, tuple) else (200, valeur)
        route.fulfill(status=statut, body=json.dumps(corps), content_type="application/json")

    def liberer(self):
        for route in self.en_attente:
            self.repondre(route, route.request.url.split("/api/v1", 1)[1])
        self.en_attente, self.retenir = [], set()

    def envoyes(self, chemin):
        return [corps for _, appele, corps, _ in self.appels if appele == chemin]


@pytest.fixture(scope="module")
def adresse():
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    fil = threading.Thread(target=serveur.run, daemon=True)
    fil.start()
    limite = time.monotonic() + 20
    while not serveur.started:
        assert time.monotonic() < limite, "le serveur de test ne démarre pas"
        time.sleep(.05)
    yield f"http://127.0.0.1:{serveur.servers[0].sockets[0].getsockname()[1]}/"
    serveur.should_exit = True
    fil.join(timeout=10)


@pytest.fixture(scope="module")
def navigateur():
    with sync_api.sync_playwright() as playwright:
        try:
            ouvert = playwright.chromium.launch(
                executable_path=os.getenv("PLAYWRIGHT_CHROMIUM") or None,
                args=["--disable-3d-apis"],  # le dégradé remplace l'artère : tests rapides et repli vérifié
            )
        except sync_api.Error as exc:
            pytest.skip(f"Chromium de Playwright indisponible : {exc.message.splitlines()[0]}")
        yield ouvert
        ouvert.close()


@pytest.fixture
def page(navigateur, adresse):
    contexte = navigateur.new_context(viewport={"width": 1366, "height": 768}, reduced_motion="reduce", locale="fr-FR")
    ouverte = contexte.new_page()
    ouverte.set_default_timeout(5000)
    ouverte.erreurs = []
    ouverte.on("pageerror", lambda exc: ouverte.erreurs.append(str(exc)))
    ouverte.on("console", lambda m: ouverte.erreurs.append(m.text) if "Content Security Policy" in m.text else None)
    ouverte.api = ApiSimulee(ouverte)
    ouverte.goto(adresse)
    yield ouverte
    contexte.close()
    assert ouverte.erreurs == []


def connecter(page, role="user", catalogue=()):
    page.api.role, page.api.catalogue = role, list(catalogue)
    page.get_by_label("Email").fill("personne@example.invalid")
    page.get_by_label("Mot de passe").fill("mot-de-passe-de-test")
    page.get_by_role("button", name="Se connecter").click()
    expect(page.get_by_role("button", name="Demander")).to_be_visible()


def onglet(page, nom):
    page.get_by_role("navigation").get_by_role("button", name=nom).click()


def demander(page, texte="Question fictive"):
    page.locator("#champ-question").fill(texte)
    page.get_by_role("button", name="Demander").click()


# ---------- Session ----------

def test_connexion_envoie_le_jeton_et_deconnexion_efface_tout(page):
    expect(page.get_by_role("navigation")).to_be_hidden()
    expect(page.locator("#artere")).to_be_hidden()  # sans WebGL, le dégradé reste
    connecter(page)
    assert page.api.envoyes("/auth/login") == [{"email": "personne@example.invalid", "password": "mot-de-passe-de-test"}]
    assert all(jeton == "Bearer jeton-de-test" for _, chemin, _, jeton in page.api.appels if chemin != "/auth/login")
    expect(page.get_by_text("personne@example.invalid")).to_be_visible()
    page.api.reponses["/questions"] = reponse(answer="Texte privé. [1]")
    demander(page, "question privée")
    expect(page.locator("#volet-reponse")).to_contain_text("Texte privé.")
    page.get_by_role("button", name="Se déconnecter").click()
    expect(page.get_by_label("Email")).to_be_focused()
    assert "privé" not in page.content()
    assert page.locator("#champ-question").input_value() == page.get_by_label("Mot de passe").input_value() == ""


def test_actualiser_deconnecte_et_rien_n_est_stocke(page):
    connecter(page)
    assert page.evaluate("[localStorage.length, sessionStorage.length, document.cookie]") == [0, 0, ""]
    page.reload()
    expect(page.get_by_label("Email")).to_be_visible()


def test_connexion_refusee(page):
    page.api.reponses["/auth/login"] = erreur(401, "invalid_credentials", "Identifiants invalides.")
    page.get_by_label("Email").fill("personne@example.invalid")
    page.get_by_label("Mot de passe").fill("faux")
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_have_text("Email ou mot de passe incorrect.")
    page.api.reponses["/auth/login"] = "coupure"
    page.keyboard.press("Enter")
    expect(page.get_by_role("alert")).to_contain_text("Vérifiez que l'API est disponible")


def test_401_ramene_a_la_connexion(page):
    connecter(page)
    page.api.reponses["/questions"] = reponse(answer="Texte privé. [1]")
    demander(page)
    expect(page.locator("#volet-reponse")).to_contain_text("Texte privé.")
    page.api.reponses["/history"] = erreur(401, "not_authenticated", "Jeton expiré.")
    onglet(page, "Historique")
    expect(page.get_by_role("alert")).to_have_text("Session expirée. Reconnectez-vous.")
    expect(page.get_by_label("Email")).to_be_visible()
    assert "Texte privé" not in page.content()


def test_un_volet_qui_arrive_ne_decale_pas_la_page(page):
    connecter(page)
    page.emulate_media(reduced_motion="no-preference")
    page.evaluate("""() => {
        const volet = document.querySelector('#volet-recherche');
        volet.style.visibility = 'visible'; volet.scrollIntoView({ inline: 'end' });
    }""")
    assert page.evaluate("[scrollX, document.body.scrollLeft, document.querySelector('main').scrollLeft]") == [0, 0, 0]
    assert page.locator(".marque").bounding_box()["x"] == 28


# ---------- Question ----------

def test_question_et_sources(page):
    connecter(page)
    page.api.reponses["/questions"] = reponse()
    demander(page, "Quelle est la définition ?")
    volet = page.locator("#volet-reponse")
    expect(volet.get_by_role("heading", level=2)).to_have_text("Quelle est la définition ?")
    expect(volet).to_contain_text("Réponse documentaire.")
    expect(volet).to_contain_text(AVERTISSEMENT)
    expect(volet.locator(".source")).to_contain_text("Extrait fictif 1.")
    volet.get_by_role("button", name="Voir la source 2").click()
    expect(volet.locator(".source")).to_contain_text("Document 2")
    expect(volet.locator(".source")).to_contain_text("Organisme fictif, page 3")
    assert "REF_TECHNIQUE" not in volet.inner_text() and "version-2" not in volet.inner_text()
    # Le Chromium de test n'a pas de lecteur PDF : on relève l'adresse confiée au nouvel onglet.
    page.evaluate("""() => { window.open = (adresse, cible) => (window.ouvert = {
        cible, document: {}, close() {}, location: { replace(url) { window.ouvert.url = url; } } }); }""")
    volet.get_by_role("button", name="Ouvrir le PDF page 3").click()
    limite = time.monotonic() + 5
    while not page.evaluate("window.ouvert.url") and time.monotonic() < limite:
        page.wait_for_timeout(50)
    assert re.fullmatch(r"blob:http://127\.0\.0\.1:\d+/[\w-]+#page=3", page.evaluate("window.ouvert.url"))
    assert page.evaluate("[window.ouvert.cible, window.ouvert.opener]") == ["_blank", None]
    lecture = next(appel for appel in page.api.appels if appel[1].endswith("/pdf"))
    assert lecture[1] == "/documents/versions/version-2/pdf" and lecture[3] == "Bearer jeton-de-test"
    assert page.api.envoyes("/questions") == [{"question": "Quelle est la définition ?"}]


def test_pdf_indisponible_garde_la_source(page):
    connecter(page)
    page.api.reponses["/questions"] = reponse()
    page.api.reponses["/documents/versions/version-1/pdf"] = erreur(404, "file_unavailable", "Le fichier source est indisponible.")
    demander(page)
    page.get_by_role("button", name="Ouvrir le PDF page 2").click()
    expect(page.locator(".source")).to_contain_text("Le fichier source est indisponible.")
    expect(page.locator(".source")).to_contain_text("Extrait fictif 1.")


@pytest.mark.parametrize("statut", ["clarification_required", "insufficient_evidence"])
def test_absence_de_reponse_affiche_le_message(page, statut):
    connecter(page)
    page.api.reponses["/questions"] = reponse(status=statut, answer=None, message="Message de l'API.", citations=[])
    demander(page, "Hors corpus")
    expect(page.locator("#volet-reponse")).to_contain_text("Message de l'API.")
    page.get_by_role("button", name="Modifier ma question").click()
    expect(page.locator("#champ-question")).to_have_value("Hors corpus")


def test_une_abstention_montre_les_passages_les_plus_proches(page):
    connecter(page)
    page.api.reponses["/questions"] = reponse(status="insufficient_evidence", answer=None, message="Voici les passages les plus proches.")
    demander(page, "Hypertension")
    volet = page.locator("#volet-reponse")
    expect(volet).to_contain_text("Voici les passages les plus proches.")
    expect(volet).to_contain_text("Extrait fictif 1.")
    volet.get_by_role("button", name="Voir la source 2").click()
    expect(volet).to_contain_text("Extrait fictif 2.")
    if dossier := os.environ.get("CAPTURE_T21"):
        page.screenshot(path=dossier)


def test_refus_d_urgence_en_grand_panneau(page):
    connecter(page)
    page.api.reponses["/questions"] = erreur(422, "urgent_orientation", "Appelez immédiatement les secours.")
    demander(page, "Douleur")
    volet = page.locator("#volet-reponse")
    expect(volet).to_have_class(re.compile("urgence"))
    expect(volet.get_by_role("alert")).to_have_text("Appelez immédiatement les secours.")
    expect(volet).to_have_css("background-color", "rgb(92, 16, 36)")
    expect(volet.get_by_role("button", name="Réessayer")).to_have_count(0)
    page.api.reponses["/questions"] = erreur(422, "personal_medical_request", "Demande personnelle refusée.")
    volet.get_by_role("button", name="Poser une autre question").click()
    demander(page, "Mon traitement")
    expect(volet).to_contain_text("Demande personnelle refusée.")
    expect(volet).not_to_have_class(re.compile("urgence"))


@pytest.mark.parametrize(("statut", "code"), [(502, "ollama_invalid_response"), (503, "ollama_unavailable"), (504, "ollama_timeout")])
def test_erreur_du_service_puis_nouvel_essai(page, statut, code):
    connecter(page)
    page.api.reponses["/questions"] = erreur(statut, code, f"Message {statut} de l'API.")
    demander(page)
    expect(page.locator("#volet-reponse").get_by_role("alert")).to_have_text(f"Message {statut} de l'API.")
    page.api.reponses["/questions"] = reponse()
    page.get_by_role("button", name="Réessayer").click()
    expect(page.locator("#volet-reponse")).to_contain_text("Réponse documentaire.")
    assert len(page.api.envoyes("/questions")) == 2


def test_question_vide_non_envoyee(page):
    connecter(page)
    demander(page, "   ")
    expect(page.get_by_role("alert")).to_have_text("Saisissez une question.")
    assert page.api.envoyes("/questions") == []


def test_reponse_conservee_et_une_seule_generation(page):
    connecter(page, catalogue=[document("v1", "Document choisi")])
    page.api.retenir = {"/questions"}
    page.api.reponses["/questions"] = reponse()
    demander(page, "Question longue")
    expect(page.locator("#scene-attente")).to_contain_text("écoulée")
    expect(page.locator("[data-chrono]").first).to_have_text("1 seconde écoulée")
    onglet(page, "Analyse")
    page.get_by_role("button", name="Document choisi").click()
    expect(page.get_by_role("button", name="Résumer ce document")).to_be_disabled()
    expect(page.locator("#volet-analyse")).to_contain_text("Une génération est déjà en cours (question)")
    page.api.liberer()
    expect(page.get_by_role("button", name="Résumer ce document")).to_be_enabled()
    onglet(page, "Question")
    expect(page.locator("#volet-reponse")).to_contain_text("Réponse documentaire.")
    assert len(page.api.envoyes("/questions")) == 1


def test_texte_html_malveillant_affiche_comme_du_texte(page):
    piege = "<img src=x onerror=\"window.pirate=1\"><script>window.pirate=1</script>"
    connecter(page, role="admin", catalogue=[document("v1", piege, source=piege, source_url="javascript:window.pirate=1")])
    page.api.reponses["/questions"] = reponse(answer=f"{piege} [1]", citations=[citation(title=piege, excerpt=piege, source=piege, source_url="javascript:alert(1)")])
    page.api.reponses["/history"] = [{"id": "h", "question": piege, "answer": piege, "created_at": "2026-12-24T09:00:00+00:00", "citations": []}]
    demander(page, piege)
    expect(page.locator("#volet-reponse h2")).to_have_text(piege)
    expect(page.locator("#volet-reponse .paragraphe")).to_contain_text(piege)
    expect(page.locator(".source")).to_contain_text(piege)
    for nom in ("Documents", "Analyse", "Historique", "Administration"):
        onglet(page, nom)
        expect(page.locator(".volet.ouvert")).to_contain_text(piege)
    assert page.evaluate("window.pirate") is None
    assert page.locator("main img, main script, main a[href^='javascript']").count() == 0


# ---------- Autres écrans du lecteur ----------

def test_catalogue_filtre_et_n_affiche_que_les_valides(page):
    connecter(page, role="admin", catalogue=[
        document("v1", "Mesure"), document("v2", "Sel", category="hygiene_vie", language="en"), document("v3", "Projet", status="draft"),
    ])
    onglet(page, "Documents")
    volet = page.locator("#volet-documents")
    expect(volet.get_by_role("heading", level=2)).to_have_text("2 documents validés")
    expect(volet).not_to_contain_text("Projet")
    volet.get_by_role("button", name="Hygiène de vie").click()
    expect(volet.get_by_role("heading", level=2)).to_have_text("1 document validé")
    expect(volet.locator(".doc")).to_contain_text("Sel")
    expect(volet.locator(".doc")).to_contain_text("Anglais")
    assert "hygiene_vie" not in volet.inner_text()


def test_recherche_vide_puis_resultats(page):
    connecter(page)
    onglet(page, "Recherche")
    page.api.reponses["/search"] = {"status": "no_results", "passages": []}
    page.get_by_label("Sujet à rechercher").fill("mesure")
    page.get_by_role("button", name="Rechercher").click()
    expect(page.locator("#resultats")).to_contain_text("Aucun passage")
    assert page.api.envoyes("/search") == [{"question": "mesure", "limit": 4}]
    page.api.reponses["/search"] = {"status": "ok", "passages": [{"text": "Passage trouvé.", "distance": .25, "reference": citation(1)}]}
    page.get_by_role("button", name="Rechercher").click()
    expect(page.locator("#resultats")).to_contain_text("Passage trouvé.")
    expect(page.locator("#resultats")).to_contain_text("Organisme fictif, page 2")


def test_historique_vide_puis_sources(page):
    connecter(page)
    onglet(page, "Historique")
    expect(page.locator("#volet-historique")).to_contain_text("Aucune question conservée")
    page.api.reponses["/history"] = [{
        "id": "h", "question": "Question non conservée", "answer": "", "created_at": "2026-12-24T09:05:00+00:00",
        "citations": [{"id": "c", "document_version_id": "v9", "page": 7, "excerpt": "Extrait gardé.", "rank": 1, "title": "Titre", "source": "Organisme", "source_url": None, "pdf_url": ""}],
    }]
    onglet(page, "Historique")
    volet = page.locator("#volet-historique")
    expect(volet).to_contain_text("24 décembre 2026")
    volet.get_by_text("1 source").click()
    expect(volet).to_contain_text("Extrait gardé.")
    page.api.reponses["/documents/versions/v9/pdf"] = erreur(404, "version_not_found", "Document introuvable.")
    volet.get_by_role("button", name="Ouvrir le PDF page 7").click()
    expect(volet).to_contain_text("Fichier indisponible ou retiré")


# ---------- Analyse (A6) ----------

RESUME = {
    "title": "Deuxième", "summary": "Résumé fictif.", "message": None, "covered_first_page": 2, "covered_last_page": 3,
    "passages_used": 1, "passages_selected": 1, "limits": [], "citations": [],
}


def test_une_phrase_retiree_est_signalee_sous_la_reponse(page):
    connecter(page)
    avis = "Une phrase non vérifiable a été retirée de cette réponse."
    page.api.reponses["/questions"] = reponse(answer="Texte gardé. [1]", message=avis)
    demander(page)
    volet = page.locator("#volet-reponse")
    expect(volet.locator(".message.info")).to_have_text(avis)
    expect(volet.locator(".paragraphe + .message.info")).to_be_visible()
    page.api.reponses["/questions"] = reponse(answer="Texte complet. [1]")
    page.get_by_role("button", name="Poser une autre question").click()
    demander(page)
    expect(volet).to_contain_text("Texte complet.")
    expect(volet.locator(".message.info")).to_have_count(0)


def test_les_limites_d_une_analyse_sont_lisibles(page):
    connecter(page, catalogue=[document("v1", "Long")])
    limites = ["Résumé appuyé sur 12 passages représentatifs sur 48.", "Document long : résumé en plusieurs étapes."]
    page.api.reponses["/summarize"] = {**RESUME, "limits": limites}
    onglet(page, "Analyse")
    page.get_by_role("button", name="Long").click()
    page.get_by_role("button", name="Résumer ce document").click()
    expect(page.locator(".resultat .message")).to_have_text(limites)


def test_resume_avec_plage_et_erreur_affichee(page):
    connecter(page, catalogue=[document("v1", "Premier"), document("v2", "Deuxième"), document("v3", "Projet", status="draft")])
    onglet(page, "Analyse")
    expect(page.locator("#volet-analyse .doc")).to_have_count(2)
    page.get_by_role("button", name="Deuxième").click()
    page.get_by_role("button", name="Limiter à des pages").click()
    page.get_by_label("Première page").fill("5")
    page.get_by_label("Dernière page").fill("3")
    page.get_by_role("button", name="Résumer ce document").click()
    expect(page.locator("#volet-analyse")).to_contain_text("La première page doit précéder la dernière.")
    assert page.api.envoyes("/summarize") == []
    page.api.reponses["/summarize"] = RESUME
    page.get_by_label("Première page").fill("2")
    page.get_by_role("button", name="Résumer ce document").click()
    expect(page.locator(".resultat")).to_contain_text("Résumé de « Deuxième »")
    expect(page.locator(".resultat")).to_contain_text("Résumé fictif.")
    assert page.api.envoyes("/summarize") == [{"version_id": "v2", "first_page": 2, "last_page": 3}]
    page.api.reponses["/classify"] = erreur(503, "ollama_unavailable", "Modèle indisponible.")
    page.get_by_role("button", name="Classement", exact=True).click()
    page.get_by_role("button", name="Classer ce document").click()
    expect(page.locator(".resultat")).to_contain_text("Modèle indisponible.")


def test_a6_la_selection_suit_la_version_quand_le_catalogue_change(page):
    connecter(page, catalogue=[document("v0", "Retiré ensuite"), document("v1", "Premier"), document("v2", "Deuxième")])
    onglet(page, "Analyse")
    page.get_by_role("button", name="Deuxième").click()
    page.api.catalogue = [document("v1", "Premier"), document("v2", "Deuxième")]
    page.api.reponses["/classify"] = {
        "title": "Deuxième", "status": "classified", "primary_category": "facteurs_risque", "secondary_categories": ["suivi"],
        "justification": "Justification.", "message": None, "passages_used": 1, "passages_selected": 1, "limits": [], "evidence": [],
    }
    page.get_by_role("button", name="Classement", exact=True).click()
    page.get_by_role("button", name="Classer ce document").click()
    expect(page.locator(".resultat")).to_contain_text("Classement de « Deuxième »")
    expect(page.locator(".resultat")).to_contain_text("Catégorie proposée : Facteurs de risque")
    assert page.api.envoyes("/classify") == [{"version_id": "v2"}]


def test_a6_document_retire_aucune_analyse_ne_part(page):
    connecter(page, catalogue=[document("v1", "Premier"), document("v2", "Deuxième")])
    onglet(page, "Analyse")
    page.get_by_role("button", name="Deuxième").click()
    page.api.catalogue = [document("v1", "Premier")]
    page.get_by_role("button", name="Résumer ce document").click()
    expect(page.locator("#volet-analyse").get_by_role("alert")).to_contain_text("Choisissez-en un autre")
    expect(page.locator("#volet-analyse .doc")).to_have_count(1)
    assert page.api.envoyes("/summarize") == page.api.envoyes("/classify") == []


# ---------- Administration (A5) ----------

def test_administration_invisible_pour_un_lecteur(page):
    connecter(page, role="user")
    expect(page.get_by_role("navigation").get_by_role("button", name="Administration")).to_have_count(0)
    assert page.locator("#volet-administration .contenu").inner_text() == ""


def test_a5_chaque_version_a_ses_propres_boutons(page):
    connecter(page, role="admin", catalogue=[document("corpus", "Corpus"), document("brouillon", "Fictif", status="draft")])

    def transition(statut):
        def appliquer():
            page.api.catalogue = [document("corpus", "Corpus"), document("brouillon", "Fictif", status=statut)]
            return {"status": statut, "sync_status": "synchronized", "sync_indexed": 1, "sync_removed": 0}
        return appliquer

    page.api.reponses["/documents/versions/brouillon/validate"] = transition("validated")
    page.api.reponses["/documents/versions/brouillon/withdraw"] = transition("withdrawn")
    onglet(page, "Administration")
    fictif = page.locator('[data-version="brouillon"]')
    fictif.get_by_role("button", name="Valider").click()
    expect(fictif).to_contain_text("Validé")
    fictif.get_by_role("button", name="Retirer").click()
    confirmation = page.get_by_role("alertdialog")
    expect(confirmation).to_contain_text("« Fictif », version 1")
    confirmation.get_by_role("button", name="Annuler").click()
    assert not any(chemin.endswith("/withdraw") for _, chemin, _, _ in page.api.appels)
    fictif.get_by_role("button", name="Retirer").click()
    confirmation.get_by_role("button", name="Retirer ce document").click()
    expect(fictif.locator(".etiquette")).to_have_text("Retiré")
    mutations = [chemin for methode, chemin, _, _ in page.api.appels if methode == "POST" and "/versions/" in chemin]
    assert mutations == ["/documents/versions/brouillon/validate", "/documents/versions/brouillon/withdraw"]


def test_le_resultat_d_un_retrait_reste_visible_en_bas_de_liste(page):
    connecter(page, role="admin", catalogue=[document(f"v{i:02}", f"Document {i:02}") for i in range(14)])
    page.api.reponses["/documents/versions/v13/withdraw"] = {
        "status": "withdrawn", "sync_status": "failed", "sync_indexed": 0, "sync_removed": 0, "sync_error": "index_indisponible",
    }
    onglet(page, "Administration")
    page.locator('[data-version="v13"]').get_by_role("button", name="Retirer").click()
    page.get_by_role("button", name="Retirer ce document").click()
    avis = page.locator("#volet-administration").get_by_role("alert")
    expect(avis).to_contain_text("La synchronisation de l'index a échoué")
    assert page.locator("#volet-administration").evaluate("volet => volet.scrollTop") > 200
    expect(avis).to_be_in_viewport(ratio=1)


def test_resultat_inconnu_reconciliation_et_modele(page):
    connecter(page, role="admin", catalogue=[document("v1", "Projet", status="draft")])
    page.api.reponses["/documents/versions/v1/validate"] = "coupure"
    onglet(page, "Administration")
    page.get_by_role("button", name="Valider").click()
    expect(page.locator("#volet-administration")).to_contain_text("Résultat inconnu")
    page.get_by_role("button", name="Index et modèle").click()
    page.api.reponses["/documents/index/reconcile"] = {"status": "synchronized", "indexed": 1, "removed": 0, "error": None}
    page.get_by_role("button", name="Réconcilier l’index").click()
    expect(page.locator("#volet-administration")).to_contain_text("Index aligné")
    assert page.api.envoyes("/diagnostics/model") == []
    page.api.reponses["/diagnostics/model"] = {"model": "modele", "reply": "Bonjour"}
    page.get_by_role("button", name="Tester le modèle").click()
    expect(page.locator("#resultat-modele")).to_contain_text("Le modèle local a répondu.")
    assert len(page.api.envoyes("/diagnostics/model")) == 1


def test_depot_d_un_nouveau_document(page):
    connecter(page, role="admin")
    onglet(page, "Administration")
    page.get_by_role("button", name="Déposer").click()
    envoi = page.locator("form").get_by_role("button", name="Déposer")
    envoi.click()
    expect(page.locator("#volet-administration").get_by_role("alert")).to_contain_text("obligatoires")
    page.get_by_label("Titre *").fill("Document fictif")
    page.get_by_label("Organisme *").fill("Organisme")
    page.get_by_label("Catégorie *").select_option(label="Hygiène de vie")
    page.get_by_label("PDF *").set_input_files({"name": "fictif.pdf", "mimeType": "application/pdf", "buffer": PDF})
    page.api.reponses["/documents"] = lambda: (
        (201, {"version_number": 1, "page_count": 2, "status": "draft", "sync_status": "pending"})
        if page.api.appels[-1][0] == "POST" else [document("v1", "Document fictif", status="draft")])
    envoi.click()
    expect(page.locator("#volet-administration")).to_contain_text("déposée en brouillon (2 pages)")
    corps = next(corps for methode, chemin, corps, _ in page.api.appels if (methode, chemin) == ("POST", "/documents"))
    texte = corps.decode("utf-8", "replace") if isinstance(corps, bytes) else str(corps)
    assert "hygiene_vie" in texte and "fictif.pdf" in texte and "document_id" not in texte
