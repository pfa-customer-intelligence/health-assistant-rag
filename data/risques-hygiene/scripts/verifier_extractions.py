
from pathlib import Path
import re

BASE_DIR = Path(__file__).resolve().parent.parent
DOSSIER_TXT = BASE_DIR / "textes_extraits"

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
    else:
        print("Résultat : VÉRIFICATION NÉCESSAIRE")


def main():

    fichiers = sorted(DOSSIER_TXT.glob("*.txt"))

    print(f"Nombre de fichiers TXT : {len(fichiers)}")

    for fichier in fichiers:
        verifier_fichier(fichier)


if __name__ == "__main__":
    main()
