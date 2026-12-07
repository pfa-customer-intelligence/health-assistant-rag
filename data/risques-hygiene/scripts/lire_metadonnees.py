
from pathlib import Path
import pymupdf

DOSSIER = Path(__file__).resolve().parent.parent / "documents_originaux"

for fichier in sorted(DOSSIER.glob("*.pdf")):
    doc = pymupdf.open(fichier)
    print("\n" + "=" * 70)
    print("FICHIER :", fichier.name)
    print("NOMBRE DE PAGES :", len(doc))
    print("METADONNEES :", doc.metadata)

    print("\nTEXTE DE LA PREMIERE PAGE :")
    print(doc[0].get_text("text")[:1500])

    doc.close()
