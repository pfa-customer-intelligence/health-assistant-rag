"""Mots du domaine documentaire : ils départagent les questions dont les passages sont peu proches (A3).

La liste vient des six catégories du projet et des titres des catalogues du corpus. Le nom d'une
autre maladie n'y entre pas, ni un mot commun à toute la médecine (« traitement », « symptôme »).
"""

import re

from business.safety import normalized

# Mots et expressions entiers, sans accents, français puis anglais.
_DOMAIN = (
    # Définition et mesure
    r"hypertensions?|hypertendue?s?|hypertensi(?:f|fs|ve|ves)|hypotensions?|hta|tensions?|tensionnel(?:le)?s?|"
    r"pressions? arterielles?|systoliques?|diastoliques?|mm ?hg|brassards?|tensiometres?|automesures?|mapa|"
    # Facteurs de risque, hygiène de vie et complications
    r"sels?|sodium|potassium|sedentarite|sedentaires?|activites? physiques?|cardiovasculaires?|"
    # Traitements
    r"antihypertenseurs?|diuretiques?|iec|ara ?(?:2|ii)?|betabloquants?|beta[- ]bloquants?|inhibiteurs? calciques?|"
    # Anglais
    r"hypertensives?|blood pressures?|systolic|diastolic|cuffs?|salt|sedentary|physical activit(?:y|ies)|"
    r"cardiovascular|antihypertensives?|diuretics?|beta[- ]blockers?"
)
_PATTERN = re.compile(rf"\b(?:{_DOMAIN})\b")


def mentions_domain(question: str) -> bool:
    return bool(_PATTERN.search(normalized(question)))
