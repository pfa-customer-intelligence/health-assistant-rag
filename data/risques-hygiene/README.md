





q
# T02 — Documents sur les risques et l'hygiène de vie

## Contenu
- `catalogue_sources/catalogue_T02.csv` : catalogue des sources du lot (titre, source, date, pages).
- `scripts/` : scripts de préparation du lot.

## Reproduire le lot
Prérequis : Python 3 (version : À COMPLÉTER), bibliothèques : À COMPLÉTER.
Les documents originaux et les textes ne sont pas dans Git. Ils se trouvent dans `~/code/sante/corpus/risques-hygiene/`.

1. Télécharger les documents listés dans le catalogue dans `documents_originaux/`.
2. `python3 scripts/extraction_pdf.py` : extraction du texte (À COMPLÉTER : arguments).
3. `python3 scripts/nettoyer_textes.py` : nettoyage des textes.
4. Vérifications : `verification_pdf.py`, `verifier_extractions.py`, `verifier_catalogue.py`.

## Catalogue
Colonnes : À COMPLÉTER (voir l'en-tête du CSV).

## Hypothèses, limites et anomalies
À COMPLÉTER : anomalies d'extraction, doublons avec T01 et T03.
