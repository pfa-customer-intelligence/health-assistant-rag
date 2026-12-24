"""Génère le PDF fictif déposé pendant la démonstration T20.

    python scripts/pdf_demo_t20.py [--sortie CHEMIN]

Deux pages de texte extractible, sans donnée personnelle ni conseil médical. La sortie
par défaut, data/t20_demo/document_fictif_t20.pdf, est ignorée par Git.
"""

import argparse
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SORTIE = Path(__file__).resolve().parents[1] / "data/t20_demo/document_fictif_t20.pdf"
MENTION = "Document fictif de démonstration"
TITRE = "Tenue d'un carnet de mesures (exemple fictif)"
PAGES = (
    (
        "Ce document a été créé pour montrer le dépôt, la revue et la validation.",
        "Il ne vient d'aucun organisme de santé et ne contient aucune donnée personnelle.",
        "Un carnet de mesures fictif comporte une date, une heure et une valeur relevée.",
        "Les valeurs ne sont pas interprétées ici.",
    ),
    (
        "Cette seconde page sert à vérifier la pagination et l'indexation du document.",
        "Le carnet fictif est rangé avec les autres documents de démonstration.",
        "Il est retiré du catalogue à la fin de la présentation.",
        "Usage informatif : ni diagnostic, ni prescription.",
    ),
)


def generer(sortie: Path) -> Path:
    """Écrit le PDF fictif ; le contenu est identique à chaque exécution."""
    sortie.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(sortie), pagesize=A4, invariant=True)
    pdf.setTitle(TITRE)
    pdf.setSubject(MENTION)
    for numero, lignes in enumerate(PAGES, start=1):
        pdf.setFont("Helvetica-Bold", 14)
        pdf.drawString(60, 780, MENTION)
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(60, 750, TITRE)
        pdf.setFont("Helvetica", 11)
        for rang, ligne in enumerate(lignes):
            pdf.drawString(60, 715 - 20 * rang, ligne)
        pdf.drawString(60, 60, f"{MENTION} - page {numero}/{len(PAGES)}")
        pdf.showPage()
    pdf.save()
    return sortie


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sortie", type=Path, default=SORTIE)
    print(f"PDF fictif écrit : {generer(parser.parse_args().sortie)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
