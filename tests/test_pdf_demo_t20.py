"""Test du PDF fictif de la démonstration T20."""

from ai_service.indexing.pages import split_pages
from backend.documents.pdf import inspect_pdf
from scripts.pdf_demo_t20 import MENTION, generer


def test_pdf_fictif_deux_pages_extractibles_et_marquees(tmp_path):
    contenu = generer(tmp_path / "demo.pdf").read_bytes()
    resultat = inspect_pdf(contenu)
    assert resultat.page_count == 2
    assert resultat.has_extractable_text is True
    assert all(MENTION in page for page in split_pages(resultat.text))
    assert generer(tmp_path / "bis.pdf").read_bytes() == contenu
