"""Affiche les métadonnées et le début de la première page des PDF du lot T02."""

import argparse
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


for fichier in sorted((dossier_corpus() / "documents_originaux").glob("*.pdf")):
    doc = pymupdf.open(fichier)
    print("\n" + "=" * 70)
    print("FICHIER :", fichier.name)
    print("NOMBRE DE PAGES :", len(doc))
    print("METADONNEES :", doc.metadata)

    print("\nTEXTE DE LA PREMIERE PAGE :")
    print(doc[0].get_text("text")[:1500])

    doc.close()
