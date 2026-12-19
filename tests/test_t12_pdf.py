"""Tests T12 : contrôle PDF, extraction paginée et séparateur U+000C."""

from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from ai_service.indexing.pages import split_pages
from backend.documents.pdf import InvalidPdf, inspect_pdf


def make_pdf(labels, empty_pages=()):
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, invariant=True)
    page_index = 0
    for index in range(len(labels) + len(empty_pages)):
        if index not in empty_pages:
            pdf.drawString(72, 720, labels[page_index])
            page_index += 1
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_pdf_pages_count_and_text_separator():
    content = inspect_pdf(make_pdf(["Page un", "Page deux"], empty_pages=(1,)))
    assert content.page_count == 3
    assert content.has_extractable_text is True
    pages = split_pages(content.text)
    assert pages[0] == "Page un"
    assert pages[1] == ""
    assert pages[2] == "Page deux"


def test_pdf_without_text_is_flagged():
    content = inspect_pdf(make_pdf([], empty_pages=(0,)))
    assert content.page_count == 1
    assert content.has_extractable_text is False
    assert split_pages(content.text) == [""]


@pytest.mark.parametrize("payload", [b"", b"not a pdf", b"%PDF-1.4 broken"])
def test_invalid_pdf_is_rejected(payload):
    with pytest.raises(InvalidPdf):
        inspect_pdf(payload)


def test_oversized_pdf_is_rejected(monkeypatch):
    import backend.documents.pdf as pdf_module

    monkeypatch.setattr(pdf_module, "MAX_PDF_BYTES", 10)
    with pytest.raises(InvalidPdf):
        inspect_pdf(make_pdf(["Contenu"]))
