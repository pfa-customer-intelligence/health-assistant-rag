"""Lecture du texte paginé d'un document : une liste de pages, numérotées à partir de 1."""

import re

PAGE_SEPARATOR = "\f"
# Format d'extraction du lot T02 : ========== PAGE n ==========
_T02_MARKER = re.compile(r"^={5,} PAGE (\d+) ={5,}[ \t]*$", re.MULTILINE)
_NO_TEXT_NOTE = re.compile(r"^\[Aucun texte extractible[^\]\n]*\][ \t]*$", re.MULTILINE)


def split_pages(text: str) -> list[str]:
    """Retourne le texte de chaque page physique (page n = résultat[n - 1]).

    Deux formats sont acceptés : le séparateur U+000C du contrat documentaire (lots T01 et
    T03) et les repères ``========== PAGE n ==========`` du lot T02. Les pages sans texte
    restent présentes, vides, pour conserver la numérotation. L'en-tête de fichier T02 et
    les notes « Aucun texte extractible » sont des notes de qualité : elles ne sont jamais
    indexées.
    """
    markers = list(_T02_MARKER.finditer(text))
    if markers and PAGE_SEPARATOR not in text:
        pages: list[str] = []
        for position, marker in enumerate(markers):
            number = int(marker.group(1))
            if number != position + 1:
                raise ValueError(f"Repères de page non consécutifs : {number} à la place de {position + 1}")
            end = markers[position + 1].start() if position + 1 < len(markers) else len(text)
            body = _NO_TEXT_NOTE.sub("", text[marker.end():end])
            pages.append(body.strip())
        return pages
    return [page.strip() for page in text.split(PAGE_SEPARATOR)]
