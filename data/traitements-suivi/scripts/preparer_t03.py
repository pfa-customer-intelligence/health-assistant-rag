"""Extrait les sections relues des versions exactes enregistrées au catalogue T03."""

import argparse
import csv
import hashlib
import re
import unicodedata
from pathlib import Path

import pymupdf


CATALOGUE = Path(__file__).resolve().parents[1] / "catalogue_sources" / "catalogue_T03.csv"
VERSION_PYMUPDF = "2.1"

# Les indices de blocs, à partir de zéro, suivent l'ordre interne des PDF vérifiés.
# Leur réorganisation sur certaines pages suit l'ordre de lecture du document.
BLOCS_RELUS = {
    "DOC_T03_01": {
        9: range(0, 5),
        25: range(4, 15),
        26: range(1, 7),
        27: range(0, 5),
        33: range(1, 10),
        34: range(1, 5),
    },
    "DOC_T03_02": {
        17: (1, 2, 14, 15, 16, 17, 18, 19),
        26: (1, 3, 4, 5, 6, 7),
    },
    "DOC_T03_03": {
        1: (18, 10, 8, 7, 11, 12, 13, 14, 9, 1, 2),
    },
    "DOC_T03_04": {
        1: range(2, 10),
    },
}

LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"})


def nettoyer_bloc(texte):
    texte = unicodedata.normalize("NFC", texte.translate(LIGATURES))
    texte = re.sub(r"\u00ad\s*\n\s*", "", texte)
    texte = texte.replace("\u00ad", "").replace("\x07", "").replace("\x00", "")
    return "\n".join(" ".join(ligne.split()) for ligne in texte.splitlines()).strip()


def preparer_document(fiche, corpus):
    reference = fiche["id_document"]
    source = corpus / "documents_originaux" / fiche["nom_fichier"]
    empreinte = hashlib.sha256(source.read_bytes()).hexdigest()
    if empreinte != fiche["sha256"]:
        raise ValueError(f"{reference} : le PDF diffère de la version relue.")

    selection = BLOCS_RELUS[reference]
    pages_attendues = tuple(map(int, fiche["pages_retenues"].split(",")))
    if tuple(selection) != pages_attendues:
        raise ValueError(f"{reference} : le catalogue et la sélection divergent.")

    with pymupdf.open(source) as document:
        if len(document) != int(fiche["pages"]) or not all(1 <= n <= len(document) for n in selection):
            raise ValueError(f"{reference} : pagination incohérente.")
        pages = [""] * len(document)
        for page, indices in selection.items():
            blocs = document[page - 1].get_text("blocks", sort=False)
            textes = [bloc[4] for bloc in blocs if bloc[6] == 0]
            if max(indices) >= len(textes):
                raise ValueError(f"{reference}, page {page} : blocs d’extraction introuvables.")
            morceaux = [textes[indice] for indice in indices]
            if reference == "DOC_T03_04":
                # Cet article contient des espaces typographiques internes après certaines ligatures.
                morceaux = [re.sub(r"([ﬀﬁﬂﬃﬄ]) +(?=[a-z])", r"\1", bloc) for bloc in morceaux]
            morceaux = [nettoyer_bloc(bloc) for bloc in morceaux]
            if any(not morceau or "\ufffd" in morceau for morceau in morceaux):
                raise ValueError(f"{reference}, page {page} : texte à contrôler.")
            pages[page - 1] = "\n\n".join(morceaux)

    return reference, "\f".join(pages)


def preparer_lot(catalogue, corpus, verifier):
    with catalogue.open(encoding="utf-8-sig", newline="") as fichier:
        fiches = list(csv.DictReader(fichier, delimiter=";"))
    identifiants = {fiche["id_document"] for fiche in fiches}
    if len(identifiants) != len(fiches) or identifiants != BLOCS_RELUS.keys():
        raise ValueError("Le catalogue doit contenir exactement les références relues.")

    resultats = [preparer_document(fiche, corpus) for fiche in fiches]
    dossier = corpus / "textes_nettoyes"
    if not verifier:
        dossier.mkdir(exist_ok=True)

    for reference, texte in resultats:
        sortie = dossier / f"{reference}.txt"
        contenu = texte.encode("utf-8")
        if verifier:
            if sortie.read_bytes() != contenu:
                raise ValueError(f"{reference} : le texte existant diffère de l’extraction.")
        else:
            sortie.write_bytes(contenu)
        operation = "vérifiées" if verifier else "exportées"
        print(f"{reference} : {texte.count(chr(12)) + 1} positions de page {operation}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus-dir", type=Path, required=True, help="Dossier local traitements-suivi, hors Git.")
    parser.add_argument("--catalogue", type=Path, default=CATALOGUE, help="Chemin vers le catalogue T03.")
    parser.add_argument("--check", action="store_true", help="Comparer les textes existants, en lecture seule.")
    args = parser.parse_args()

    corpus = args.corpus_dir.resolve()
    if any((parent / ".git").exists() for parent in (corpus, *corpus.parents)):
        parser.error("Le dossier du corpus doit être situé hors d’un dépôt Git.")
    if pymupdf.VersionBind != VERSION_PYMUPDF:
        parser.error(f"Utiliser PyMuPDF {VERSION_PYMUPDF}, dont l’ordre des blocs a été vérifié.")

    try:
        preparer_lot(args.catalogue, corpus, args.check)
    except (OSError, ValueError) as erreur:
        parser.error(str(erreur))


if __name__ == "__main__":
    main()
