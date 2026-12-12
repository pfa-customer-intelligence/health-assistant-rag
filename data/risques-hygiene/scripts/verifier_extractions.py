"""Contrôle la structure des textes extraits du lot T02."""

import argparse
import re
import sys
from pathlib import Path


def dossier_corpus():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus-dir",
        type=Path,
        default=Path(__file__).resolve().parents[4] / "corpus" / "risques-hygiene",
        help="Dossier local du lot, hors du dépôt Git.",
    )
    return parser.parse_args().corpus_dir.resolve()

def verifier_fichier(fichier):

    texte = fichier.read_text(encoding="utf-8")

    pages = re.findall(
        r"========== PAGE (\d+) ==========",
        texte
    )

    numeros = list(map(int, pages))

    pages_manquantes = sorted(
        set(range(1, max(numeros) + 1)) - set(numeros)
    ) if numeros else []

    caracteres = len(texte)
    pages_vides = texte.count(
        "[Aucun texte extractible sur cette page."
    )

    print("\n" + "=" * 65)
    print(f"DOCUMENT : {fichier.name}")
    print("=" * 65)
    print(f"Nombre de pages référencées : {len(numeros)}")
    print(f"Première page : {numeros[0] if numeros else 'Aucune'}")
    print(f"Dernière page : {numeros[-1] if numeros else 'Aucune'}")
    print(f"Pages manquantes : {pages_manquantes}")
    print(f"Pages sans texte extractible : {pages_vides}")
    print(f"Nombre de caractères : {caracteres}")
    print(f"Encodage UTF-8 : OK")

    if not pages_manquantes and numeros:
        print("Résultat : STRUCTURE DES PAGES VALIDE")
        return True
    print("Résultat : VÉRIFICATION NÉCESSAIRE")
    return False


def main():

    fichiers = sorted((dossier_corpus() / "textes_extraits").glob("*.txt"))

    print(f"Nombre de fichiers TXT : {len(fichiers)}")
    if not fichiers:
        sys.exit(1)

    resultats = [verifier_fichier(fichier) for fichier in fichiers]
    if not all(resultats):
        sys.exit(1)


if __name__ == "__main__":
    main()
