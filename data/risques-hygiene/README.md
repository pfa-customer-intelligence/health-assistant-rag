# T02 — Documents sur les risques et l'hygiène de vie

## Contenu
- `catalogue_sources/catalogue_T02.csv` : catalogue des sources du lot, une ligne par document.
- `scripts/` : scripts de préparation et de contrôle du lot.

Les PDF originaux et les textes extraits ne sont pas dans Git. Ils restent dans le corpus local, à côté du dépôt : `~/code/sante/corpus/risques-hygiene/`.

## Reproduire le lot
Prérequis : Python 3.11 et PyMuPDF (`python -m pip install "PyMuPDF>=1.24.3"`).

Depuis la racine du dépôt, avec `corpus/` et le dépôt côte à côte :

1. Télécharger les documents listés dans le catalogue (`source_url`) dans `../corpus/risques-hygiene/documents_originaux/`, sous le `nom_fichier` du catalogue.
2. Vérifier les PDF : `python data/risques-hygiene/scripts/verification_pdf.py`
3. Extraire le texte : `python data/risques-hygiene/scripts/extraction_pdf.py` (écrit dans `textes_extraits/`).
4. Nettoyer le texte : `python data/risques-hygiene/scripts/nettoyer_textes.py` (écrit dans `textes_nettoyes/`).
5. Contrôler les extractions : `python data/risques-hygiene/scripts/verifier_extractions.py`
6. Contrôler le catalogue : `python data/risques-hygiene/scripts/verifier_catalogue.py`
7. Contrôler les doublons : `python data/risques-hygiene/scripts/verifier_doublons.py`

Tous les scripts acceptent `--corpus-dir CHEMIN` pour un autre emplacement du corpus local (par défaut `../corpus/risques-hygiene`). Ils s'arrêtent avec un code d'erreur si un contrôle échoue.

## Catalogue
Colonnes de `catalogue_T02.csv` (UTF-8, séparateur `;`) :

| Colonne | Contenu |
| --- | --- |
| `id_document` | Référence unique du document (`DOC_T02_xx`). |
| `nom_fichier` | Nom du PDF dans `documents_originaux/`. |
| `titre` | Titre du document. |
| `organisme` | Organisme éditeur. |
| `annee` | Année de publication. |
| `langue` | Code de langue (`fr`, `en`). |
| `theme` | Thème du document. |
| `categorie` | Code de catégorie T04 : `facteurs_risque` pour `DOC_T02_01`, `hygiene_vie` pour les autres. |
| `description` | Résumé du contenu. |
| `source_url` | Page institutionnelle ou lien de téléchargement. |
| `pages` | Nombre de pages du PDF. |
| `statut_extraction` | Résultat du contrôle d'extraction. |

## Doublons
- `verifier_doublons.py` calcule l'empreinte SHA-256 de chaque PDF du lot et signale les fichiers identiques. Il compare aussi les titres et les liens du catalogue avec ceux des autres lots (`data/*/catalogue_sources/*.csv`).
- Le rapport mondial OMS 2025 (`DOC_T02_01`) traite aussi des complications et du suivi. Il est compté une seule fois, dans T02, et T03 le cite avec cette même référence.
- Le contrôle avec le catalogue T01 reste à faire quand il sera publié.

## Hypothèses, limites et anomalies
- `DOC_T02_03` contient une page sans texte extractible. Elle est signalée dans le texte extrait et doit être vérifiée visuellement avant l'indexation.
- Les cinq documents sont en anglais. Les réponses en français s'appuieront sur ces sources traduites au moment de la génération.
- La correspondance entre la colonne `theme` et les codes de catégorie de T04 (`facteurs_risque`, `hygiene_vie`) est à fixer avant l'import.
- Les documents restent soumis à la validation du référent avant l'indexation.
