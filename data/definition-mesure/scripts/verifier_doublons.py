"""Signale les doublons du lot T01 : PDF identiques et documents déjà référencés par un autre lot."""

import argparse
import csv
import hashlib
import sys
from pathlib import Path

LOT = Path(__file__).resolve().parents[1]
CATALOGUE = LOT / "catalogue_sources" / "catalogue_T01.csv"


def lire_catalogue(chemin):
    with chemin.open(encoding="utf-8-sig", newline="") as fichier:
        return [fiche for fiche in csv.DictReader(fichier, delimiter=";") if fiche.get("id_document")]


def normaliser(texte):
    return " ".join((texte or "").lower().split())


def liens(fiche):
    return {fiche.get(champ) for champ in ("source_url", "pdf_url") if fiche.get(champ)}


def motifs_communs(fiche, autre):
    motifs = []
    if normaliser(fiche["titre"]) == normaliser(autre.get("titre")):
        motifs.append("même titre")
    if liens(fiche) & liens(autre):
        motifs.append("même lien")
    if fiche["sha256"] and fiche["sha256"] == autre.get("sha256"):
        motifs.append("même empreinte")
    return motifs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, help="Dossier local definition-mesure : compare aussi les PDF.")
    parser.add_argument(
        "--autre-catalogue",
        type=Path,
        action="append",
        default=[],
        help="Catalogue d'un autre lot absent de data/ (option répétable).",
    )
    args = parser.parse_args()

    try:
        fiches = lire_catalogue(CATALOGUE)
        autres = sorted(
            {c.resolve() for c in LOT.parent.glob("*/catalogue_sources/*.csv")}
            | {c.resolve() for c in args.autre_catalogue}
        )
        autres = [(chemin, lire_catalogue(chemin)) for chemin in autres if chemin != CATALOGUE.resolve()]
    except OSError as erreur:
        print("ERREUR :", erreur)
        sys.exit(1)
    doublons = 0
    absents = 0

    if args.corpus_dir:
        empreintes = {}
        dossier = args.corpus_dir.resolve() / "documents_originaux"
        for fiche in fiches:
            pdf = dossier / fiche["nom_fichier"]
            if not pdf.is_file():
                absents += 1
                print(f"ERREUR : {fiche['id_document']} : PDF absent du corpus local, empreinte non calculée")
                continue
            empreinte = hashlib.sha256(pdf.read_bytes()).hexdigest()
            if empreinte in empreintes:
                doublons += 1
                print(f"DOUBLON : {fiche['id_document']} est identique à {empreintes[empreinte]}")
            empreintes.setdefault(empreinte, fiche["id_document"])

    for position, fiche in enumerate(fiches):
        for autre in fiches[position + 1:]:
            motifs = motifs_communs(fiche, autre)
            if motifs:
                doublons += 1
                print(f"DOUBLON : {fiche['id_document']} et {autre['id_document']} ({', '.join(motifs)})")
        for chemin, fiches_autres in autres:
            for autre in fiches_autres:
                motifs = motifs_communs(fiche, autre)
                if motifs:
                    doublons += 1
                    print(
                        f"DOUBLON : {fiche['id_document']} figure aussi dans {chemin.name} "
                        f"({autre['id_document']}, {', '.join(motifs)})"
                    )

    print(f"Documents contrôlés : {len(fiches)}, catalogues comparés : {len(autres)}, doublons : {doublons}")
    if doublons or absents:
        sys.exit(1)


if __name__ == "__main__":
    main()
