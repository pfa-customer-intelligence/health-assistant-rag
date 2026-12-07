
from pathlib import Path
import re
import unicodedata

BASE_DIR = Path(__file__).resolve().parent.parent

DOSSIER_SOURCE = BASE_DIR / "textes_extraits"
DOSSIER_DESTINATION = BASE_DIR / "textes_nettoyes"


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
    DOSSIER_DESTINATION.mkdir(parents=True, exist_ok=True)

    fichiers = sorted(DOSSIER_SOURCE.glob("*.txt"))

    if not fichiers:
        print("Aucun fichier TXT trouvé.")
        return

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
