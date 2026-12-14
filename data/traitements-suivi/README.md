# T03 — Traitements, complications et suivi de l’hypertension

Le lot couvre les traitements, les complications et le suivi de l’hypertension. Il réunit trois PDF institutionnels en français et une étude de cohorte en anglais qui complète la couverture des complications cardiovasculaires. Il suit la convention documentaire proposée dans la [PR T05](https://github.com/pfa-customer-intelligence/health-assistant-rag/pull/27). Les quatre sources sont en `draft` dans le catalogue. L’indexation commence après validation par le groupe, selon la [procédure de validation du corpus](../../docs/t06.md#validation-du-corpus). Pour l’usage des documents, voir le [README du dépôt](../../README.md).

| Fichier ou dossier | Contenu |
| --- | --- |
| [catalogue_T03.csv](catalogue_sources/catalogue_T03.csv) | Une ligne par document, avec la provenance, les pages retenues et l’empreinte SHA-256. |
| [rapport_qualite.md](rapport_qualite.md) | Sections retenues, limites et décisions de revue. |
| [preparer_t03.py](scripts/preparer_t03.py) | Extraction et contrôle du texte à partir des PDF locaux. |

## Reproduire le lot

Crée le dossier `corpus/traitements-suivi/documents_originaux/` à côté du dépôt Git. Enregistre les PDF sous le `nom_fichier` indiqué dans le catalogue. Retrouve chaque original depuis `pdf_url` ou sa page institutionnelle `source_url`.

Pour l’OMS, le lien de téléchargement direct peut varier. La [fiche de l’édition française](https://www.who.int/fr/publications/b/59565) donne l’ISBN 978-92-4-006146-0. Pour consulter la fiche de l’Assurance Maladie, ouvre « fiche HTA – Médecin » depuis la page institutionnelle du catalogue. Pour l’usage des documents, voir le [README du dépôt](../../README.md).

Depuis la racine du dépôt, dans un environnement Python 3.11, installe la version testée et indique le chemin du lot local. L’exemple suppose que `corpus/` et le dépôt sont côte à côte.

```sh
python -m pip install "PyMuPDF==2.1"
python data/traitements-suivi/scripts/preparer_t03.py --corpus-dir "../corpus/traitements-suivi"
python data/traitements-suivi/scripts/preparer_t03.py --corpus-dir "../corpus/traitements-suivi" --check
```

Le script vérifie l’empreinte et la pagination des originaux, puis écrit les fichiers UTF-8 dans `textes_nettoyes/` à l’intérieur du corpus local. L’option `--check` compare le contenu existant à une nouvelle extraction, sans écrire de fichier.

Le caractère U+000C sépare les pages. Pour lire la page physique `n`, utilise `texte.split("\f")[n - 1]`. Les positions qui ne figurent pas dans `pages_retenues` sont vides. Pour le découpage T06, conserve les deux références lorsqu’une phrase se poursuit sur la page suivante. Les conditions de population du guide OMS, exposées en page physique 9, doivent rester associées à ses recommandations.

## Remise à l’équipe

Les PDF et les textes nettoyés restent dans le corpus local. Le catalogue et les scripts peuvent être versionnés. Conserve une seule référence pour un document qui couvre plusieurs thèmes et valide les correspondances avec T01 et T02 avant l’intégration. Les identifiants de document et de version de T04 seront associés aux références du catalogue lors du dépôt.

Voir [l’issue T03](https://github.com/pfa-customer-intelligence/health-assistant-rag/issues/3) et la [condition de passage de la phase 1](https://github.com/pfa-customer-intelligence/health-assistant-rag/issues/21).
