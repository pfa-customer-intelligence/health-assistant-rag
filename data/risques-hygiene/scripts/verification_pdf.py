"""Vérifie que les PDF du lot T02 s'ouvrent et contiennent du texte."""

import argparse
import sys
from pathlib import Path

import pymupdf


def dossier_corpus():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=Path(__file__).resolve().parents[4] / "corpus" / "risques-hygiene",
        help="Dossier local du lot, hors du dépôt Git.",
    )
    return parser.parse_args().corpus_dir.resolve()

def verifier_pdf(chemin_pdf):
    print("\n" + "=" * 65)
    print(f"FICHIER : {chemin_pdf.name}")
    print("=" * 65)

    try:
        with pymupdf.open(chemin_pdf) as document:
            metadata = document.metadata

            print(f"Nombre de pages : {len(document)}")
            print(f"Titre : {metadata.get('title') or 'Non renseigné'}")
            print(f"Auteur : {metadata.get('author') or 'Non renseigné'}")

            pages_avec_texte = 0
            total_caracteres = 0

            for numero, page in enumerate(document, start=1):
                texte = page.get_text("text").strip()

                if texte:
                    pages_avec_texte += 1
                    total_caracteres += len(texte)

            print(f"Pages avec texte : {pages_avec_texte}/{len(document)}")
            print(f"Nombre total de caractères extraits : {total_caracteres}")

            if pages_avec_texte == len(document):
                print("Résultat : Toutes les pages contiennent du texte.")
            elif pages_avec_texte > 0:
                print("Résultat : Certaines pages ne contiennent pas de texte extractible.")
            else:
                print("Résultat : Aucun texte extractible. Vérification OCR nécessaire.")

    except Exception as erreur:
        print(f"ERREUR : {erreur}")
        return False
    return True


def main():
    fichiers = sorted((dossier_corpus() / "documents_originaux").glob("*.pdf"))

    if not fichiers:
        print("Aucun PDF trouvé dans le dossier.")
        sys.exit(1)

    print(f"Nombre de PDF trouvés : {len(fichiers)}")

    resultats = [verifier_pdf(fichier) for fichier in fichiers]
    if not all(resultats):
        sys.exit(1)


if __name__ == "__main__":
    main()
