"""Extrait le texte des PDF du lot T02, page par page."""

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


def extraire_pdf(chemin_pdf, DOSSIER_TXT):
    print(f"\nTraitement : {chemin_pdf.name}")

    with pymupdf.open(chemin_pdf) as document:
        contenu = []

        metadata = document.metadata

        contenu.append(f"DOCUMENT : {chemin_pdf.name}")
        contenu.append(f"TITRE : {metadata.get('title') or 'Non renseigné'}")
        contenu.append(f"AUTEUR : {metadata.get('author') or 'Non renseigné'}")
        contenu.append(f"NOMBRE DE PAGES : {len(document)}")

        pages_vides = []

        for numero, page in enumerate(document, start=1):
            texte = page.get_text("text", sort=True).strip()

            contenu.append(f"\n========== PAGE {numero} ==========\n")

            if texte:
                contenu.append(texte)
            else:
                contenu.append(
                    "[Aucun texte extractible sur cette page. "
                    "Vérification visuelle ou OCR nécessaire.]"
                )
                pages_vides.append(numero)

        chemin_txt = DOSSIER_TXT / f"{chemin_pdf.stem}.txt"

        chemin_txt.write_text(
            "\n".join(contenu),
            encoding="utf-8"
        )

        print(f"Fichier créé : {chemin_txt.name}")
        print(f"Pages avec texte : {len(document) - len(pages_vides)}/{len(document)}")
        print(f"Pages à vérifier : {pages_vides or 'Aucune'}")


def main():
    corpus = dossier_corpus()
    DOSSIER_TXT = corpus / "textes_extraits"
    DOSSIER_TXT.mkdir(parents=True, exist_ok=True)
    fichiers = sorted((corpus / "documents_originaux").glob("*.pdf"))

    if not fichiers:
        print("Aucun PDF trouvé.")
        sys.exit(1)

    print(f"Nombre de PDF trouvés : {len(fichiers)}")

    erreurs = 0
    for fichier in fichiers:
        try:
            extraire_pdf(fichier, DOSSIER_TXT)
        except Exception as erreur:
            erreurs += 1
            print(f"ERREUR avec {fichier.name} : {erreur}")

    print("\nExtraction terminée.")
    if erreurs:
        sys.exit(1)


if __name__ == "__main__":
    main()
