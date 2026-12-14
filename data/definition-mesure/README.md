# T01 — Définition et mesure de l’hypertension

Le lot couvre la définition de l’hypertension, les seuils et les méthodes de mesure de la pression artérielle. Il réunit quatre documents institutionnels en français (France, Maroc, Canada) et un document technique de l’OMS en anglais. Il suit la [convention documentaire](../../docs/contracts/interfaces.md) du socle. Les cinq sources sont en `draft` dans le catalogue. L’indexation commence après validation par le groupe, selon la [procédure de validation du corpus](../../docs/t06.md#validation-du-corpus). Pour l’usage des documents, voir le [README du dépôt](../../README.md).

| Fichier ou dossier | Contenu |
| --- | --- |
| [catalogue_T01.csv](catalogue_sources/catalogue_T01.csv) | Une ligne par document, avec la provenance, les pages retenues, l’empreinte SHA-256 et les droits. |
| [rapport_qualite.md](rapport_qualite.md) | Sections retenues, anomalies d’extraction, limites et décisions de revue. |
| [preparer_t01.py](scripts/preparer_t01.py) | Extraction et contrôle du texte à partir des PDF locaux. |
| [verifier_catalogue.py](scripts/verifier_catalogue.py) | Contrôle de la structure du catalogue et, sur demande, des PDF. |
| [verifier_doublons.py](scripts/verifier_doublons.py) | Recherche des doublons dans le lot et avec les catalogues des autres lots. |

## Sources

| Référence | Document | Éditeur | Date | Langue | Pages retenues |
| --- | --- | --- | --- | --- | --- |
| `DOC_T01_01` | Prise en charge de l’hypertension artérielle de l’adulte, fiche mémo | Haute Autorité de santé et SFHTA (France) | Septembre 2016 | fr | 2 et 3 |
| `DOC_T01_02` | Mesures de la pression artérielle pour le diagnostic et le suivi du patient hypertendu | Société française d’hypertension artérielle (France) | Novembre 2011 | fr | 1 et 2 |
| `DOC_T01_03` | Recommandations de bonnes pratiques médicales, ALD n° 14 : l’hypertension artérielle de l’adulte, guide du praticien | Ministère de la Santé du Maroc, ANAM, Société marocaine des sciences médicales, Ordre national des médecins | Janvier 2012 | fr | 7 et 15 à 20 |
| `DOC_T01_04` | Guide de pratique clinique en soins de première ligne pour le diagnostic et le traitement de l’hypertension artérielle chez les adultes | Hypertension Canada, publié dans le JAMC | 16 juin 2025 | fr | 1 à 5 et 11 |
| `DOC_T01_05` | WHO technical specifications for automated non-invasive blood pressure measuring devices with cuff | Organisation mondiale de la Santé | 20 avril 2020 | en | 37 à 40 |

Les numéros de page sont ceux de l’ordre physique du PDF, à partir de 1. Le catalogue donne pour chaque document le lien du PDF (`pdf_url`) et la page institutionnelle (`source_url`). Pour `DOC_T01_02` et `DOC_T01_03`, cette page n’a pas été retrouvée : `source_url` reprend le lien du PDF.

## Reproduire le lot

Les PDF et les textes nettoyés sont dans le dépôt privé `health-assistant-corpus`, dossier `definition-mesure/`. Chaque PDF porte le `nom_fichier` du catalogue. Pour repartir des sources, télécharge chaque original depuis `pdf_url` et vérifie son empreinte avec le catalogue.

Le script de préparation refuse un dossier de corpus placé dans un dépôt Git. Il travaille donc dans un dossier temporaire. L’exemple suppose que le corpus est cloné dans `~/code/sante/corpus` et que les commandes partent de la racine de ce dépôt. Le lot a été préparé avec Python 3.13 et PyMuPDF 2.1, la version que le script exige.

```sh
python -m pip install "PyMuPDF==2.1"
TRAVAIL=$(mktemp -d)
mkdir "$TRAVAIL/documents_originaux"
cp ~/code/sante/corpus/definition-mesure/documents_originaux/*.pdf "$TRAVAIL/documents_originaux/"
python data/definition-mesure/scripts/preparer_t01.py --corpus-dir "$TRAVAIL"
python data/definition-mesure/scripts/preparer_t01.py --corpus-dir "$TRAVAIL" --check
python data/definition-mesure/scripts/verifier_catalogue.py --corpus-dir "$TRAVAIL"
python data/definition-mesure/scripts/verifier_doublons.py --corpus-dir "$TRAVAIL"
cp "$TRAVAIL"/textes_nettoyes/*.txt ~/code/sante/corpus/definition-mesure/textes_nettoyes/
rm -rf "$TRAVAIL"
```

Résultat attendu :

- `preparer_t01.py` affiche une ligne par document, `exportées` puis `vérifiées` avec `--check`. Il contrôle l’empreinte et le nombre de pages de chaque PDF, puis écrit `textes_nettoyes/DOC_T01_xx.txt`. L’option `--check` compare les textes existants à une nouvelle extraction, à l’octet, sans rien écrire.
- `verifier_catalogue.py` affiche `RESULTAT : CATALOGUE VALIDE`. Sans `--corpus-dir`, il contrôle seulement la structure du catalogue.
- `verifier_doublons.py` affiche `doublons : 0`. Il compare les titres, les liens et les empreintes du lot avec tous les catalogues de `data/*/catalogue_sources/`. L’option `--autre-catalogue` ajoute un catalogue situé ailleurs.

Chaque script s’arrête avec un code d’erreur si un contrôle échoue.

## Format des textes

Les textes sont en UTF-8. Le caractère U+000C sépare les pages. Pour lire la page physique `n`, utilise `texte.split("\f")[n - 1]`. Les positions qui ne figurent pas dans `pages_retenues` sont vides. Pour le découpage T06, garde les deux repères de page quand un paragraphe se poursuit sur la page suivante.

## Catalogue

`catalogue_T01.csv` est en UTF-8 avec séparateur `;`. Il reprend les colonnes du catalogue T03.

| Colonne | Contenu |
| --- | --- |
| `id_document` | Référence unique du document (`DOC_T01_xx`). |
| `nom_fichier` | Nom du PDF dans `documents_originaux/`. |
| `titre`, `organisme` | Titre et éditeur du document. |
| `date_publication`, `annee` | Date ISO quand le jour est connu, sinon l’année seule. |
| `langue`, `zone` | Code de langue (`fr`, `en`) et pays ou portée du document. |
| `categorie`, `categories_secondaires` | `definition_mesure`, puis les autres codes du contrat que le document couvre. |
| `source_url`, `pdf_url` | Page institutionnelle, ou lien du PDF quand elle n’a pas été retrouvée, et lien de téléchargement. |
| `pages`, `pages_retenues` | Nombre de pages du PDF et pages physiques extraites. |
| `sha256` | Empreinte du PDF relu. |
| `droits` | Conditions de réutilisation relevées, ou « Usage pédagogique non commercial, source citée » quand la source n’en indique pas. |
| `statut_validation` | `draft` ou `validated`. |

## Limites

Les seuils ne sont pas les mêmes dans toutes les sources : 140/90 mmHg en consultation pour les documents français et marocain, 130/80 mm Hg pour Hypertension Canada. Les deux seuils sont conservés, chacun avec sa source : l’assistant les explique sans en retenir un seul. Trois documents ont plus de dix ans : le groupe les garde, avec leur date dans le catalogue. Le détail, les anomalies d’extraction et les décisions du groupe sont dans le [rapport qualité](rapport_qualite.md).

Voir [l’issue T01](https://github.com/pfa-customer-intelligence/health-assistant-rag/issues/1).
