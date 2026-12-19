"""Contrôle serveur d'un PDF déposé et extraction du texte paginé (T12).

Le PDF doit être lisible par PyMuPDF (même bibliothèque que les préparations T01 à T03).
Le texte est transféré avec un séparateur U+000C entre les pages physiques : la page n est
l'élément n - 1, les pages vides sont conservées.
"""

from dataclasses import dataclass

import pymupdf

from ai_service.indexing.pages import PAGE_SEPARATOR

PDF_MIME_TYPE = "application/pdf"
PDF_MAGIC = b"%PDF-"
MAX_PDF_BYTES = 25 * 1024 * 1024
MAX_PAGES = 2000


class InvalidPdf(ValueError):
    """PDF absent, trop volumineux, illisible ou sans page."""


@dataclass(frozen=True)
class PdfContent:
    page_count: int
    text: str
    has_extractable_text: bool


def inspect_pdf(pdf: bytes) -> PdfContent:
    """Vérifie le type réel, la taille et la lisibilité, puis extrait le texte paginé."""
    if not pdf:
        raise InvalidPdf("Aucun fichier PDF n'a été fourni.")
    if len(pdf) > MAX_PDF_BYTES:
        raise InvalidPdf("Le PDF dépasse la taille maximale autorisée (25 Mio).")
    if not pdf.startswith(PDF_MAGIC):
        raise InvalidPdf("Le fichier fourni n'est pas un PDF valide.")
    try:
        document = pymupdf.open(stream=pdf, filetype="pdf")
    except Exception as exc:
        raise InvalidPdf("Le PDF est illisible ou endommagé.") from exc
    with document:
        page_count = document.page_count
        if page_count < 1:
            raise InvalidPdf("Le PDF ne contient aucune page.")
        if page_count > MAX_PAGES:
            raise InvalidPdf("Le PDF contient trop de pages.")
        if document.needs_pass:
            raise InvalidPdf("Le PDF protégé par mot de passe n'est pas pris en charge.")
        pages = [page.get_text("text") for page in document]
    return PdfContent(
        page_count=page_count,
        text=PAGE_SEPARATOR.join(pages),
        has_extractable_text=any(page.strip() for page in pages),
    )
