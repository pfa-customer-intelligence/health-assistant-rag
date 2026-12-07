
from pathlib import Path
import pymupdf

BASE_DIR = Path(__file__).resolve().parent.parent
DOSSIER_PDF = BASE_DIR / "documents_originaux"
DOSSIER_TXT = BASE_DIR / "textes_extraits"

DOSSIER_TXT.mkdir(parents=True, exist_ok=True)


def extraire_pdf(chemin_pdf):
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
    fichiers = sorted(DOSSIER_PDF.glob("*.pdf"))

    if not fichiers:
        print("Aucun PDF trouvé.")
        return

    print(f"Nombre de PDF trouvés : {len(fichiers)}")

    for fichier in fichiers:
        try:
            extraire_pdf(fichier)
        except Exception as erreur:
            print(f"ERREUR avec {fichier.name} : {erreur}")

    print("\nExtraction terminée.")


if __name__ == "__main__":
    main()
