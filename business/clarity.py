"""Règle fixe des questions trop vagues : elles demandent une précision, sans appel au modèle (A3).

Après retrait des mots vides et des mots génériques, une question est trop vague s'il ne reste
aucun mot utile, ou un seul sans tournure de définition (« qu'est-ce que », « c'est quoi »…).
"""

import re

from business.safety import normalized

_WORD = re.compile(r"[^\W_]+")

# Mots grammaticaux, français puis anglais, sans accents.
_EMPTY = frozenset("""
a ai aient ait alors as au aucun aucune aux avec avez avoir avons c ca car ce ceci cela celle celles celui ces
cet cette ceux chez combien comme comment d dans de des dois doit doivent donc dont du elle elles en encore entre
es est et etaient etait ete etes etre eux faire fais fait faites faut ils il j je l la le les leur leurs lui m ma
mais me meme memes mes moi moins mon n ne ni non nos notre nous on ont ou oui par pas peu peut peuvent peux plus
pour pourquoi pouvez puis qu quand que quel quelle quelles quels qui quoi s sa sans se sera ses si soit son sont
sous suis sur t ta te tes toi ton tous tout toute toutes tres tu un une va vais veut veux vont vos votre voudrais
voulez vous y
about am an and any are be can could did do does for from have how i in is it me my of or please should tell that
the there this to was were what when where which who why will with would you your
""".split())

# Mots qui n'indiquent aucun sujet : demandes, politesse, appréciations générales.
_GENERIC = frozenset("""
aide aider aidez apres autre autres avant avis besoin bien bon bonjour bonne chose choses comprendre connaitre
conseil conseils definition definitions detail details dire dis dites document documents donne donner donnez
explication explications explique expliquer expliquez general generale important importante info information
informations infos meilleur meilleure merci mieux montre montrer montrez parle parler parlez plait possible
principal principale principales principaux question questions renseignement renseignements reponse reponses
resume resumer resumez savoir simplement stp suite sujet svp truc trucs voir vraiment
advice answer answers details explain help more thanks
""".split())

_DEFINITION = re.compile(
    r"\b(?:qu'? ?est[- ]ce (?:que |qu')|c'? ?est quoi|definition (?:de |du |des |d')|"
    r"(?:que|quoi) (?:veut dire|signifie)|signification (?:de |du |des |d')|"
    r"what(?: is| are|'s)|definition of|meaning of|define)\b"
)


def needs_clarification(question: str) -> bool:
    text = normalized(question)
    useful = set(_WORD.findall(text)) - _EMPTY - _GENERIC
    return not useful or (len(useful) == 1 and not _DEFINITION.search(text))
