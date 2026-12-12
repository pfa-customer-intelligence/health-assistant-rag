"""Contrôle la structure du catalogue T01 et, sur demande, les PDF du corpus local."""

import argparse
import csv
import hashlib
import re
import sys
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue_sources" / "catalogue_T01.csv"
COLONNES = [
    "id_document", "nom_fichier", "titre", "organisme", "date_publication", "annee", "langue",
    "categorie", "categories_secondaires", "zone", "source_url", "pdf_url", "pages",
    "pages_retenues", "sha256", "droits", "statut_validation",
]
CATEGORIES = {"definition_mesure", "facteurs_risque", "hygiene_vie", "traitements", "complications", "suivi"}


def controler_fiche(fiche):
    erreurs = []
    reference = fiche["id_document"]
    if not re.fullmatch(r"DOC_T01_\d{2}", reference):
        erreurs.append("référence hors du format DOC_T01_xx")
    if not re.fullmatch(re.escape(reference) + r"_[A-Za-z0-9_]+\.pdf", fiche["nom_fichier"]):
        erreurs.append("nom de fichier sans la référence ou avec des caractères inattendus")
    for champ in ("titre", "organisme", "zone", "droits"):
        if not fiche[champ].strip():
            erreurs.append(f"champ {champ} vide")
    if fiche["date_publication"] and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fiche["date_publication"]):
        erreurs.append("date de publication hors du format AAAA-MM-JJ")
    if not re.fullmatch(r"\d{4}", fiche["annee"]):
        erreurs.append("année invalide")
    elif fiche["date_publication"] and not fiche["date_publication"].startswith(fiche["annee"]):
        erreurs.append("année différente de la date de publication")
    if fiche["langue"] not in {"fr", "en"}:
        erreurs.append(f"langue inattendue {fiche['langue']}")
    if fiche["categorie"] != "definition_mesure":
        erreurs.append("catégorie principale différente de definition_mesure")
    secondaires = [code for code in fiche["categories_secondaires"].split(",") if code]
    if any(code not in CATEGORIES for code in secondaires):
        erreurs.append("catégorie secondaire hors des codes du contrat documentaire")
    if not fiche["source_url"].startswith("https://"):
        erreurs.append("source_url absente ou hors https")
    if fiche["pdf_url"] and not fiche["pdf_url"].startswith("https://"):
        erreurs.append("pdf_url hors https")
    if not fiche["pages"].isdigit() or int(fiche["pages"]) < 1:
        erreurs.append("nombre de pages invalide")
    elif not re.fullmatch(r"\d+(,\d+)*", fiche["pages_retenues"]):
        erreurs.append("pages retenues invalides")
    else:
        retenues = [int(page) for page in fiche["pages_retenues"].split(",")]
        if retenues != sorted(set(retenues)) or retenues[0] < 1 or retenues[-1] > int(fiche["pages"]):
            erreurs.append("pages retenues hors du document, en double ou dans le désordre")
    if not re.fullmatch(r"[0-9a-f]{64}", fiche["sha256"]):
        erreurs.append("empreinte SHA-256 invalide")
    if fiche["statut_validation"] not in {"draft", "validated"}:
        erreurs.append(f"statut de validation inattendu {fiche['statut_validation']}")
    return erreurs


def controler_pdf(fiche, corpus):
    source = corpus / "documents_originaux" / fiche["nom_fichier"]
    if not source.is_file():
        return ["PDF absent du corpus local"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != fiche["sha256"]:
        return ["le PDF diffère de la version cataloguée"]
    return []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE, help="Chemin vers le catalogue T01.")
    parser.add_argument("--corpus-dir", type=Path, help="Dossier local definition-mesure : contrôle aussi les PDF.")
    args = parser.parse_args()

    try:
        with args.catalogue.open(encoding="utf-8-sig", newline="") as fichier:
            lignes = list(csv.reader(fichier, delimiter=";"))
    except OSError as erreur:
        print("ERREUR :", erreur)
        sys.exit(1)

    erreurs = []
    if not lignes or lignes[0] != COLONNES:
        erreurs.append("en-tête différent des colonnes attendues")
    documents = lignes[1:]
    if not documents:
        erreurs.append("aucun document")

    references, fichiers, empreintes = set(), set(), set()
    for numero, ligne in enumerate(documents, start=2):
        if len(ligne) != len(COLONNES):
            erreurs.append(f"ligne {numero} : {len(ligne)} champs au lieu de {len(COLONNES)}")
            continue
        fiche = dict(zip(COLONNES, ligne))
        constats = controler_fiche(fiche)
        for valeur, connues, nom in (
            (fiche["id_document"], references, "référence"),
            (fiche["nom_fichier"], fichiers, "nom de fichier"),
            (fiche["sha256"], empreintes, "empreinte"),
        ):
            if valeur in connues:
                constats.append(f"{nom} en double")
            connues.add(valeur)
        if args.corpus_dir and not constats:
            constats += controler_pdf(fiche, args.corpus_dir.resolve())
        erreurs += [f"ligne {numero} ({fiche['id_document']}) : {constat}" for constat in constats]

    print("Nombre de documents :", len(documents))
    if args.corpus_dir:
        print("PDF contrôlés dans :", args.corpus_dir.resolve())
    if erreurs:
        for erreur in erreurs:
            print("ERREUR :", erreur)
        sys.exit(1)
    print("RESULTAT : CATALOGUE VALIDE")


if __name__ == "__main__":
    main()
