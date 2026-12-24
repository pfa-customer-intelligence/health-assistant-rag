"""Contrôle la structure du catalogue T02."""

import csv
import re
import sys
from pathlib import Path

FICHIER = Path(__file__).resolve().parents[1] / "catalogue_sources" / "catalogue_T02.csv"
CATEGORIES = {"definition_mesure", "facteurs_risque", "hygiene_vie", "traitements", "complications", "suivi"}
COLONNES = [
    "id_document", "nom_fichier", "titre", "organisme", "annee", "langue",
    "theme", "categorie", "description", "source_url", "pages", "statut_extraction",
    "sha256",
]


def main():
    with FICHIER.open(encoding="utf-8-sig", newline="") as f:
        lignes = list(csv.reader(f, delimiter=";"))

    erreurs = []
    if not lignes or lignes[0] != COLONNES:
        erreurs.append("en-tête différent des colonnes attendues")
    documents = lignes[1:]
    if not documents:
        erreurs.append("aucun document")

    identifiants = set()
    for numero, ligne in enumerate(documents, start=2):
        if len(ligne) != len(COLONNES):
            erreurs.append(f"ligne {numero} : {len(ligne)} champs au lieu de {len(COLONNES)}")
            continue
        fiche = dict(zip(COLONNES, ligne))
        if fiche["id_document"] in identifiants:
            erreurs.append(f"ligne {numero} : référence en double {fiche['id_document']}")
        identifiants.add(fiche["id_document"])
        if fiche["langue"] not in {"fr", "en"}:
            erreurs.append(f"ligne {numero} : langue inattendue {fiche['langue']}")
        if fiche["categorie"] not in CATEGORIES:
            erreurs.append(f"ligne {numero} : catégorie inattendue {fiche['categorie']}")
        if not fiche["pages"].isdigit():
            erreurs.append(f"ligne {numero} : nombre de pages invalide")
        if not re.fullmatch(r"[0-9a-f]{64}", fiche["sha256"]):
            erreurs.append(f"ligne {numero} : empreinte SHA-256 invalide (64 caractères hexadécimaux attendus)")

    print("Nombre de documents :", len(documents))
    if erreurs:
        for erreur in erreurs:
            print("ERREUR :", erreur)
        sys.exit(1)
    print("RESULTAT : CATALOGUE VALIDE")


if __name__ == "__main__":
    main()
