"""Signale les doublons du lot T02 : PDF identiques et documents déjà présents dans un autre lot."""

import argparse
import csv
import hashlib
import sys
from pathlib import Path

LOT = Path(__file__).resolve().parents[1]
CATALOGUE = LOT / "catalogue_sources" / "catalogue_T02.csv"


def lire_catalogue(chemin):
    with chemin.open(encoding="utf-8-sig", newline="") as f:
        return [fiche for fiche in csv.DictReader(f, delimiter=";") if fiche.get("id_document")]


def normaliser(texte):
    return " ".join((texte or "").lower().split())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=Path(__file__).resolve().parents[4] / "corpus" / "risques-hygiene",
        help="Dossier local du lot, hors du dépôt Git.",
    )
    corpus = parser.parse_args().corpus_dir.resolve()
    fiches = lire_catalogue(CATALOGUE)
    doublons = 0

    empreintes = {}
    dossier = corpus / "documents_originaux"
    for fiche in fiches:
        pdf = dossier / fiche["nom_fichier"]
        if not pdf.exists():
            print(f"{fiche['id_document']} : PDF absent du corpus local, empreinte non calculée")
            continue
        empreinte = hashlib.sha256(pdf.read_bytes()).hexdigest()
        if empreinte in empreintes:
            doublons += 1
            print(f"DOUBLON : {fiche['id_document']} est identique à {empreintes[empreinte]}")
        empreintes[empreinte] = fiche["id_document"]

    autres = [c for c in LOT.parent.glob("*/catalogue_sources/*.csv") if c.resolve() != CATALOGUE.resolve()]
    for autre in autres:
        for fiche_autre in lire_catalogue(autre):
            for fiche in fiches:
                meme_titre = normaliser(fiche["titre"]) == normaliser(fiche_autre.get("titre"))
                meme_lien = fiche["source_url"] and fiche["source_url"] == fiche_autre.get("source_url")
                if meme_titre or meme_lien:
                    doublons += 1
                    print(f"DOUBLON : {fiche['id_document']} figure aussi dans {autre.name} ({fiche_autre['id_document']})")

    print(f"Documents contrôlés : {len(fiches)}, catalogues comparés : {len(autres)}, doublons : {doublons}")
    if doublons:
        sys.exit(1)


if __name__ == "__main__":
    main()
