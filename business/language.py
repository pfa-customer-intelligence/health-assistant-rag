"""Langue attendue d'une réponse : le français, sauf question clairement en anglais (A3)."""

import re

from business.safety import normalized

_WORD = re.compile(r"[a-z]+")

_ENGLISH = frozenset("""
are can could define do does explain for from how is meaning much of should the to what when which who why
with
""".split())
# Un seul de ces mots suffit pour répondre en français. « on », « me » et « a » existent dans les deux langues.
_FRENCH = frozenset("""
au aux avec c ce ces cette chez combien comment d dans de des doit du elle en est et faut il j l la le les ou par
peut pour pourquoi qu quand que quel quelle quelles quels qui quoi sont sur un une
""".split())


def is_english(question: str) -> bool:
    words = set(_WORD.findall(normalized(question)))
    return bool(words & _ENGLISH) and not words & _FRENCH
