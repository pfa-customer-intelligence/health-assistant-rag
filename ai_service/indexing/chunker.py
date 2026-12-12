"""Découpage en passages de 500 à 800 tokens avec chevauchement, en gardant les pages."""

import re
from bisect import bisect_right
from dataclasses import dataclass

# Version de l'algorithme : elle fait partie de la signature d'index (voir pipeline.py).
CHUNKER_VERSION = "1"
MIN_TOKENS = 500
MAX_TOKENS = 800
OVERLAP_TOKENS = 100

# Comptage approché et hors ligne : un token = un mot ou un signe de ponctuation.
# Il ne dépend d'aucun modèle ; les sous-mots d'un modèle réel sont un peu plus nombreux,
# ce qui reste très en dessous du contexte de bge-m3 (8 192 tokens).
_TOKEN = re.compile(r"\w+|[^\w\s]")
_SENTENCE_END = frozenset(".?!;:")


@dataclass(frozen=True)
class Passage:
    index: int
    text: str
    page_start: int
    page_end: int
    token_count: int


def chunk_pages(
    pages: list[str], *, min_tokens: int = MIN_TOKENS, max_tokens: int = MAX_TOKENS,
    overlap: int = OVERLAP_TOKENS,
) -> list[Passage]:
    """Découpe les pages en passages. Un passage peut couvrir plusieurs pages.

    Chaque passage fait au plus ``max_tokens`` et, sauf s'il est le seul du document,
    au moins ``min_tokens`` ; exception : un reste de plus de ``max_tokens`` mais de moins de
    ``2 * min_tokens - overlap`` tokens (un document de 801 à 899 tokens, ou la fin d'un document
    plus long) est coupé en deux passages égaux de 450 à 500 tokens. Les coupures tombent de
    préférence en fin de paragraphe, sinon en fin de phrase. Le passage suivant reprend les
    ``overlap`` derniers tokens.
    """
    if not 0 < overlap < min_tokens <= max_tokens:
        raise ValueError("Paramètres invalides : 0 < overlap < min_tokens <= max_tokens")

    full, starts, numbers = "", [], []
    for number, page in enumerate(pages, start=1):
        if page.strip():
            if full:
                full += "\n"
            starts.append(len(full))
            numbers.append(number)
            full += page.strip()
    spans = [(m.start(), m.end()) for m in _TOKEN.finditer(full)]
    total = len(spans)
    if total == 0:
        return []

    def page_of(char: int) -> int:
        return numbers[bisect_right(starts, char) - 1]

    # Une coupure est possible juste avant le token i : paragraphe (2) ou phrase (1).
    boundary = [0] * (total + 1)
    for i in range(1, total):
        gap = full[spans[i - 1][1]:spans[i][0]]
        if "\n\n" in gap:
            boundary[i] = 2
        elif full[spans[i - 1][0]:spans[i - 1][1]] in _SENTENCE_END:
            boundary[i] = 1

    def pick_end(start: int) -> int:
        low, high = start + min_tokens, start + max_tokens
        for level in (2, 1):
            for i in range(high, low - 1, -1):
                if boundary[i] >= level:
                    return i
        return high

    passages: list[Passage] = []
    start = 0
    while True:
        if total - start <= max_tokens:
            end = total
        elif total - start < 2 * min_tokens - overlap:
            # Deux passages d'au moins min_tokens sont impossibles : deux passages égaux.
            end = start + (total - start + overlap + 1) // 2
        else:
            end = pick_end(start)
            # Évite un dernier passage trop court : il garde au moins min_tokens.
            if (total - end) + overlap < min_tokens:
                end = max(start + min_tokens, total - (min_tokens - overlap))
        first, last = spans[start][0], spans[end - 1][1]
        passages.append(Passage(
            index=len(passages), text=full[first:last].strip(),
            page_start=page_of(first), page_end=page_of(last - 1), token_count=end - start,
        ))
        if end == total:
            return passages
        start = end - overlap
