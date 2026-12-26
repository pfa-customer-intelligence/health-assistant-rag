# PostgreSQL et stockage documentaire

T04 utilise PostgreSQL 16, SQLAlchemy 2, psycopg 3 et Alembic. Les modèles et l’accès aux données sont dans `backend/models/`. Les révisions Alembic sont dans `backend/migrations/versions/`.

## Schéma

Toutes les clés primaires et étrangères sont des UUID. Les horodatages sont stockés avec fuseau horaire et les dates de publication au format date.

| Table | Champs et contraintes |
| --- | --- |
| `users` | `id`, `email` unique, `password_hash`, `role` (`user`, `admin`), `created_at` |
| `documents` | `id`, `reference` facultative et unique (référence source du catalogue, ex. `DOC_T01_03`), `title`, `source`, `source_url` facultatif, `publication_date` facultative, `category`, `language`, `created_at` |
| `document_versions` | `id`, `document_id`, `version_number`, `status`, `sha256`, `file_path`, `text_path`, `mime_type`, `size_bytes`, `page_count`, `created_by`, `created_at`, `validated_by`, `validated_at`, `withdrawn_at`, `source_metadata` (instantané éditorial facultatif de la version). Numéro et empreinte uniques par document. Un index unique partiel limite à une version validée par document. Les champs de validation et retrait sont renseignés à la transition correspondante. |
| `interactions` | `id`, `user_id`, `question` déjà masquée, `answer`, `created_at`. Index par propriétaire et date, et index de date pour la purge. |
| `citations` | `id`, `interaction_id` avec suppression en cascade, `document_version_id`, `page`, `excerpt`, `rank` unique par interaction. Pages et rangs commencent à 1. |

La contrainte CHECK applique les six codes de catégorie du cahier des charges. Les lots T01 à T03 doivent utiliser ces codes.

- `definition_mesure`
- `facteurs_risque`
- `hygiene_vie`
- `traitements`
- `complications`
- `suivi`

La référence de citation reste liée à la version exacte, y compris après un retrait.

## Dépôt, transitions et indexation

Le dépôt écrit `documents/<document_id>/v<version_number>/original.pdf` et `clean.txt` sous `DOCUMENT_STORAGE_DIR` (par défaut `./data/storage`). PostgreSQL conserve des chemins relatifs à cette racine. Exécuter depuis la racine du dépôt ou configurer un chemin de stockage absolu. Sauvegarder les fichiers avec la base et limiter l’accès au répertoire au compte du service.

- `deposit_version` prend le PDF, le texte nettoyé UTF-8 et le nombre de pages fourni par l’appelant. Il calcule l’empreinte SHA-256 du PDF, refuse un doublon du même document et crée une version `draft`. Utiliser une session dédiée. Cette fonction valide sa transaction et nettoie les fichiers écrits en cas d’erreur gérée.
- `read_file` permet la relecture interne d’un dépôt, y compris pour la revue. Le backend doit vérifier les droits de consultation avant cet appel. Le résultat est en octets.
- `validate_version` permet à un administrateur de passer un `draft` à `validated`. La version validée précédente passe à `withdrawn` dans la même transaction. `withdraw_version` permet à un administrateur de retirer une version validée. Pour republier un contenu corrigé, déposer une nouvelle version.
- Sauf le dépôt, les opérations de modification laissent la gestion du commit et du rollback à l’appelant. Propager les changements à l’index après le commit PostgreSQL. Si le processus s’interrompt pendant le dépôt, rapprocher les répertoires des versions en base avant de reprendre un dépôt bloqué.

## Contrats avec les tâches en aval

| Tâche | Interface T04 |
| --- | --- |
| T06 | Utiliser `list_validated_versions` puis `read_for_index` avec l’UUID de version. La lecture renvoie le texte UTF-8 et refuse un brouillon ou un retrait. Joindre les métadonnées de `documents`, conserver l’UUID de version et les pages dans ChromaDB et retirer les passages des versions retirées. La réconciliation PostgreSQL–ChromaDB relève de l’intégration T06/T12. |
| T11 | Utiliser `users.id` comme identité et contrôler les rôles côté backend. Déduire le propriétaire de l’identité authentifiée par le JWT. |
| T12 | Utiliser le dépôt en brouillon, puis les fonctions de validation et de retrait avec l’identité authentifiée de l’administrateur. Indexer uniquement après validation. Pour le décompte des pages et le format du texte paginé, appliquer le contrat documentaire commun. |
| T13 | Passer systématiquement le `user_id` issu du JWT à `save_interaction`, `list_history` et `list_citations`. Le corps d’une requête ne fournit pas cette identité. Fournir l’UUID de version, la page, l’extrait et le rang pour chaque citation. |
| T15 | Masquer les entrées avant `save_interaction` et éviter tout contenu sensible en clair dans les journaux. Fixer la durée de conservation et planifier la commande de purge dans l’environnement cible. |

## Installation, migration et tests

Depuis la racine du dépôt, créer l’environnement et renseigner le fichier `.env` à partir de `.env.example`. Utiliser le pilote `postgresql+psycopg` dans les deux URL. Avec Compose, renseigner aussi `POSTGRES_USER`, `POSTGRES_PASSWORD` et `POSTGRES_DB`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
# Option équipe si aucun PostgreSQL local n’utilise le port 5432
docker compose up -d postgres
alembic upgrade head
python -m pytest -q
```

Pointer `DATABASE_URL` vers `sante` et `TEST_DATABASE_URL` vers une base de test dédiée `sante_test`. Le rôle de test doit pouvoir créer un schéma dans cette base. Chaque test d’intégration crée son propre schéma, l’utilise comme chemin de recherche puis le supprime. Les tests d’intégration sont ignorés lorsque `TEST_DATABASE_URL` est absente. Les fichiers d’essai, dont un PDF fictif de deux pages produit avec ReportLab, sont écrits dans un répertoire temporaire pytest. Le rollback `alembic downgrade base` supprime les tables T04 et leurs données. Le test de migration l’exécute sur un schéma isolé.

## Installation locale (WSL Ubuntu 24.04)

Installer et démarrer PostgreSQL 16 dans Ubuntu.

```sh
sudo apt update
sudo apt install postgresql-16 python3-venv
sudo service postgresql start
sudo -u postgres psql -v ON_ERROR_STOP=1
```

Créer le rôle et les bases depuis la console PostgreSQL. Le rôle propriétaire peut créer les schémas d’intégration dans `sante_test`.

```sql
CREATE ROLE sante WITH LOGIN PASSWORD '<mot_de_passe_local>';
CREATE DATABASE sante OWNER sante;
CREATE DATABASE sante_test OWNER sante;
\q
```

Depuis la racine du dépôt, copier `.env.example` vers `.env` si le fichier n’existe pas, puis y renseigner les URL locales. Git ignore `.env`.

```dotenv
DATABASE_URL=postgresql+psycopg://sante:<mot_de_passe_local>@localhost:5432/sante
TEST_DATABASE_URL=postgresql+psycopg://sante:<mot_de_passe_local>@localhost:5432/sante_test
```

<mot_de_passe_local> est un placeholder : remplacez-le par un mot de passe local avant d’exécuter ces commandes. Ne réutilisez pas un secret d’un autre environnement.

Installer les dépendances, appliquer la migration et lancer la suite de tests.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
alembic upgrade head
python -m pytest -q
```

## Conservation et chiffrement

`HISTORY_RETENTION_DAYS` vaut 30 par défaut. La commande supprime les interactions strictement antérieures au seuil calculé et PostgreSQL supprime leurs citations par cascade. Elle affiche le nombre d’interactions supprimées.

```sh
python -m backend.models.purge
```

Hors local, configurer TLS côté PostgreSQL et définir au minimum `sslmode=require` dans `DATABASE_URL`. Utiliser `sslmode=verify-full` avec une autorité de confiance pour vérifier l’identité du serveur. Protéger au repos le disque PostgreSQL, le stockage documentaire et les sauvegardes par chiffrement de l’environnement. Le prototype ne chiffre pas les champs au niveau applicatif. Aligner la rétention des sauvegardes sur la politique de conservation retenue.
