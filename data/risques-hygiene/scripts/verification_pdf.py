
from pathlib import Path
import fitz  # PyMuPDF

# Dossier contenant les PDF originaux
DOSSIER_PDF = Path(__file__).resolve().parent.parent / "documents_originaux"

def verifier_pdf(chemin_pdf):
    print("\n" + "=" * 65)
    print(f"FICHIER : {chemin_pdf.name}")
    print("=" * 65)

    try:
        with fitz.open(chemin_pdf) as document:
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


def main():
    fichiers = sorted(DOSSIER_PDF.glob("*.pdf"))

    if not fichiers:
        print("Aucun PDF trouvé dans le dossier.")
        return

    print(f"Nombre de PDF trouvés : {len(fichiers)}")

    for fichier in fichiers:
        verifier_pdf(fichier)


if __name__ == "__main__":
    main()
