"""T06 : pages et découpage, sans base de données ni modèle."""

import os
from pathlib import Path

import pytest

from ai_service.indexing.chunker import MAX_TOKENS, MIN_TOKENS, OVERLAP_TOKENS, chunk_pages
from ai_service.indexing.pages import split_pages


def paragraphs(n: int, words: int = 60, tag: str = "mot") -> str:
    return "\n\n".join(" ".join(f"{tag}{p}_{i}" for i in range(words)) + "." for p in range(n))


def test_split_pages_form_feed_keeps_empty_pages():
    assert split_pages("a\fb\f\fd") == ["a", "b", "", "d"]


def test_split_pages_t02_markers_and_quality_notes():
    text = (
        "DOCUMENT : X.pdf\nTITRE : Non renseigné\n\n"
        "========== PAGE 1 ==========\n\nBonjour\n\n"
        "========== PAGE 2 ==========\n\n"
        "[Aucun texte extractible sur cette page. Vérification visuelle ou OCR nécessaire.]\n\n"
        "========== PAGE 3 ==========\n\nSuite\n"
    )
    assert split_pages(text) == ["Bonjour", "", "Suite"]


def test_split_pages_rejects_missing_marker():
    with pytest.raises(ValueError):
        split_pages("========== PAGE 1 ==========\nx\n========== PAGE 3 ==========\ny")


def test_short_document_is_one_passage_with_its_pages():
    passages = chunk_pages(["", "un texte court.", "", "suite."])
    assert len(passages) == 1
    assert (passages[0].page_start, passages[0].page_end) == (2, 4)


def test_empty_document_gives_no_passage():
    assert chunk_pages(["", "  "]) == []


def test_sizes_overlap_and_determinism():
    pages = [paragraphs(8, tag=f"p{k}x") for k in range(12)]
    first = chunk_pages(pages)
    assert first == chunk_pages(pages)
    assert len(first) > 3
    for passage in first:
        assert passage.token_count <= MAX_TOKENS
    for passage in first[:-1] + first[-1:]:
        assert passage.token_count >= MIN_TOKENS
    # Chevauchement : la fin d'un passage rouvre le suivant.
    for before, after in zip(first, first[1:]):
        tail = before.text.split()[-10:]
        assert " ".join(tail) in after.text
    assert [p.index for p in first] == list(range(len(first)))


def test_pages_are_tracked_across_page_breaks():
    pages = [paragraphs(10, tag=f"q{k}z") for k in range(6)]
    passages = chunk_pages(pages)
    assert passages[0].page_start == 1
    assert passages[-1].page_end == 6
    assert all(p.page_start <= p.page_end for p in passages)
    assert all(a.page_start <= b.page_start for a, b in zip(passages, passages[1:]))


def test_hard_cut_when_no_boundary():
    pages = [" ".join(f"w{i}" for i in range(2000))]  # aucune ponctuation
    passages = chunk_pages(pages)
    assert max(p.token_count for p in passages) == MAX_TOKENS
    assert min(p.token_count for p in passages) >= MIN_TOKENS


@pytest.mark.parametrize("n", [801, 850, 899, 900])
def test_rest_between_800_and_900_tokens_is_split_evenly(n):
    passages = chunk_pages([" ".join(f"w{i}" for i in range(n))])
    assert len(passages) == 2
    assert all(p.token_count <= MAX_TOKENS for p in passages)
    if n < 2 * MIN_TOKENS - OVERLAP_TOKENS:
        assert abs(passages[0].token_count - passages[1].token_count) <= 1
    else:
        assert all(p.token_count >= MIN_TOKENS for p in passages)


def test_invalid_parameters():
    with pytest.raises(ValueError):
        chunk_pages(["x"], overlap=600)


CORPUS = os.environ.get("CORPUS_DIR")


@pytest.mark.skipif(not CORPUS, reason="CORPUS_DIR (clone de health-assistant-corpus) non défini")
def test_real_corpus_pages_match_catalogue():
    root = Path(CORPUS)
    files = sorted(root.glob("*/textes_nettoyes/*.txt"))
    assert files
    for path in files:
        pages = split_pages(path.read_text(encoding="utf-8"))
        passages = chunk_pages(pages)
        assert passages, path.name
        assert passages[-1].page_end <= len(pages)
        assert all(p.token_count <= MAX_TOKENS for p in passages)
        if len(passages) > 1:
            assert all(p.token_count >= MIN_TOKENS for p in passages), path.name
        # Aucune note de qualité T02 indexée.
        assert not any("Aucun texte extractible" in p.text or "========== PAGE" in p.text for p in passages)
