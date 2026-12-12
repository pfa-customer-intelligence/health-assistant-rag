"""Nettoie les textes extraits du lot T02."""

import argparse
import re
import sys
import unicodedata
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


def nettoyer_texte(texte):
    # Uniformiser les caractères Unicode
    texte = unicodedata.normalize("NFC", texte)

    # Remplacer les espaces spéciaux
    texte = texte.replace("\u00a0", " ")
    texte = texte.replace("\u2009", " ")

    # Supprimer les caractères de contrôle inutiles
    texte = "".join(
        caractere for caractere in texte
        if caractere in "\n\t" or ord(caractere) >= 32
    )

    lignes_nettoyees = []

    for ligne in texte.splitlines():
        # Supprimer les espaces au début et à la fin
        ligne = ligne.strip()

        # Réduire les espaces multiples
        ligne = re.sub(r"[ \t]+", " ", ligne)

        lignes_nettoyees.append(ligne)

    # Réduire les lignes vides consécutives
    texte = "\n".join(lignes_nettoyees)
    texte = re.sub(r"\n{3,}", "\n\n", texte)

    return texte.strip() + "\n"


def main():
    corpus = dossier_corpus()
    DOSSIER_SOURCE = corpus / "textes_extraits"
    DOSSIER_DESTINATION = corpus / "textes_nettoyes"
    DOSSIER_DESTINATION.mkdir(parents=True, exist_ok=True)

    fichiers = sorted(DOSSIER_SOURCE.glob("*.txt"))

    if not fichiers:
        print("Aucun fichier TXT trouvé.")
        sys.exit(1)

    print("DÉBUT DU NETTOYAGE")
    print("Nombre de fichiers :", len(fichiers))

    for fichier in fichiers:
        contenu = fichier.read_text(encoding="utf-8")
        contenu_nettoye = nettoyer_texte(contenu)

        destination = DOSSIER_DESTINATION / fichier.name
        destination.write_text(
            contenu_nettoye,
            encoding="utf-8"
        )

        print("\nFichier :", fichier.name)
        print("Taille originale :", len(contenu), "caractères")
        print("Taille nettoyée :", len(contenu_nettoye), "caractères")
        print("Statut : NETTOYÉ")

    print("\nNETTOYAGE TERMINÉ")
    print("Dossier de sortie :", DOSSIER_DESTINATION)


if __name__ == "__main__":
    main()
