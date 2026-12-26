# Guide administrateur — Assistant Santé

**Pour qui ?** Ce guide s'adresse à la personne qui installe l'application, crée les comptes et gère les documents. Il suppose de savoir ouvrir un terminal et exécuter une commande. L'usage quotidien est décrit dans le [guide utilisateur](guide_utilisateur.md), et le fonctionnement interne dans le [dossier technique](dossier_technique.md).

Toutes les commandes se lancent depuis la racine du dépôt, sous Linux ou WSL. Les équivalents PowerShell sont dans [T18](t18.md#équivalents-powershell).

## Sommaire

- [Installer et démarrer](#installer-et-démarrer)
- [Comptes et rôles](#comptes-et-rôles)
- [Gérer les documents](#gérer-les-documents)
- [Réconcilier l'index](#réconcilier-lindex)
- [Vérifier le modèle](#vérifier-le-modèle)
- [Sauvegarder et restaurer](#sauvegarder-et-restaurer)
- [Purger l'historique](#purger-lhistorique)
- [Mettre à jour](#mettre-à-jour)
- [Sécurité hors du poste local](#sécurité-hors-du-poste-local)
- [Ce que l'interface ne permet pas](#ce-que-linterface-ne-permet-pas)
- [Dépannage](#dépannage)

## Installer et démarrer

### Avec Docker, en une commande

Docker est le seul prérequis. Le premier lancement télécharge environ 6 Go (images et modèles), puis reprend les données d'une sauvegarde :

```bash
scripts/lancer_docker.sh --sauvegarde CHEMIN_DE_LA_SAUVEGARDE   # premier lancement
scripts/lancer_docker.sh                                        # lancements suivants
scripts/lancer_docker.sh --arreter                              # arrêt, données gardées
```

Sans sauvegarde, `--corpus CHEMIN_DU_CORPUS` charge et indexe les documents (près d'une heure sans carte graphique). Avec une carte NVIDIA, ajoutez `--gpu`. Les comptes et leur mot de passe sont dans `.env.docker`. Détail : [T21](t21.md#docker).

### Sans Docker

Résumé, une fois PostgreSQL 16, Ollama et le corpus en place :

```bash
cp .env.example .env && chmod 600 .env   # puis renseigner DATABASE_URL et JWT_SECRET
scripts/installer.sh --corpus-dir ../corpus
scripts/demarrer.sh
```

La procédure complète, avec les prérequis et les réglages sans carte graphique, est dans [T18](t18.md#installation-pas-à-pas). Trois points à retenir :

- La première installation dure environ 54 minutes sur la machine de référence. Une nouvelle exécution ne prend que quelques secondes et ne réindexe rien.
- Sans carte graphique, réglez `OLLAMA_TIMEOUT_SECONDS=300` dans `.env`.
- Si le port 8000 est occupé, choisissez-en un autre : `API_PORT=8001 scripts/demarrer.sh`.

L'interface est disponible sur `http://127.0.0.1:8000`, le même port que l'API. `Ctrl+C` arrête le service lancé par le script. Pour contrôler `.env` sans rien afficher de secret :

```bash
.venv/bin/python scripts/lire_env.py --verifier > /dev/null && echo "Configuration complète"
```

Gardez bien `> /dev/null` : sans cette redirection, la commande affiche les valeurs, mots de passe compris.

## Comptes et rôles

| Rôle | Droits |
| --- | --- |
| `user` (lecteur) | Question, historique personnel, documents validés, recherche, résumé et classement. |
| `admin` | Mêmes droits, plus le dépôt, la validation, le retrait, la réconciliation et le test du modèle. |

Un compte se crée uniquement en ligne de commande :

```bash
.venv/bin/python -m backend.auth.create_user --email lecteur@example.invalid
.venv/bin/python -m backend.auth.create_user --email admin@example.invalid --role admin
```

Pour une démonstration, `scripts/comptes_demo.py` crée les deux comptes à partir de `DEMO_LECTEUR_EMAIL`, `DEMO_ADMIN_EMAIL` et `DEMO_MOT_DE_PASSE` dans `.env`.

Le mot de passe est demandé deux fois, sans s'afficher. Il doit compter de 8 à 128 caractères. La commande confirme avec « Compte créé : … ». Transmettez le mot de passe par un canal sûr : l'utilisateur ne pourra pas le changer lui-même.

Le chargement du corpus crée aussi le compte technique `admin-dev@example.invalid`. Il n'a pas de mot de passe utilisable et sert seulement d'auteur aux validations.

## Gérer les documents

Connectez-vous avec un compte `admin`, puis ouvrez « Administration » dans le menu. L'écran comporte trois parties : « Déposer », « Versions » et « Index et modèle ».

Une version passe par trois états : « Brouillon », « Validé », puis « Retiré ». Seules les versions validées sont visibles des lecteurs et utilisées par l'assistant.

### Déposer un nouveau document

1. Dans « Déposer », gardez « Nouveau document ».
2. Renseignez « Titre * », « Organisme * » et « Catégorie * ». La référence, la page web et la date sont facultatives. N'inventez pas une date inconnue : laissez le champ vide.
3. Ajoutez le fichier dans « PDF * » : 25 Mio et 2 000 pages au maximum, avec du texte extractible et sans mot de passe. Un document numérisé en images est refusé.
4. Cliquez sur « Déposer ». La page affiche la liste des versions et le message « … version 1 déposée en brouillon (… pages). »

![Liste des versions après l'envoi d'un document fictif, avec la confirmation du brouillon](images/administration-depot.png)

Ne déposez pas une seconde fois le même fichier après la confirmation : sans référence de catalogue, un second document identique est créé, et il ne peut pas être supprimé. Avec une référence, le second envoi est refusé par « Cette référence de catalogue existe déjà. ». Renseignez donc une référence dès que possible.

### Valider une version

La validation est une décision humaine. Avant de valider, vérifiez la source, la date, l'intérêt pour l'hypertension, l'absence de données personnelles et les droits d'usage. La règle du groupe est décrite dans [T06](t06.md#validation-du-corpus).

1. Dans « Versions », repérez la ligne du document. Les brouillons sont en haut de la liste.
2. Cliquez sur « Ouvrir le PDF » et relisez-le.
3. Cliquez sur « Valider », sur la même ligne, et attendez le message « … validé. Index synchronisé (1 version indexée, 0 retirée). »

![Version fictive validée, avec les boutons de sa propre ligne](images/administration-revue.png)

Chaque version a ses propres boutons : il n'y a pas de sélection à vérifier.

Un petit document s'indexe en quelques secondes. Un long document peut demander plusieurs minutes, voire plus d'une demi-heure sans carte graphique. Ne fermez pas la page. Si « Résultat inconnu » s'affiche, contrôlez le statut de la version avant de recommencer.

### Déposer une nouvelle version

Une version validée ne se modifie pas. Pour corriger un texte ou des informations, déposez une nouvelle version :

1. Dans « Déposer », choisissez « Nouvelle version », puis le document dans « Document à remplacer ».
2. Si besoin, corrigez des champs. Les champs vides reprennent les valeurs actuelles. Un même PDF est refusé pour un même document, même si seules les informations changent.
3. Ajoutez le PDF, cliquez sur « Déposer », puis validez la nouvelle version dans « Versions ».

À la validation, l'ancienne version est retirée automatiquement.

### Retirer une version

Sur la ligne de la version validée, cliquez sur « Retirer ». Une confirmation rappelle le titre : vérifiez-le, puis cliquez sur « Retirer ce document ». Le message « … retiré. Index synchronisé (0 version indexée, 1 retirée). » confirme le retrait. La version disparaît du catalogue des lecteurs et de l'index. Le fichier reste stocké et visible des administrateurs. **Le retrait est définitif** : pour republier le contenu, il faut déposer une nouvelle version avec un fichier différent.

## Réconcilier l'index

L'index de recherche doit contenir exactement les versions validées. Si une validation affiche « La synchronisation de l'index a échoué », la version est bien validée mais l'assistant ne la trouve pas encore.

1. Corrigez la cause, souvent Ollama arrêté.
2. Dans « Index et modèle », cliquez sur « Réconcilier l'index ».
3. Le message « Index aligné : … » confirme la reprise.

L'opération peut être relancée sans créer de doublon. L'équivalent en ligne de commande est `.venv/bin/python -m ai_service.indexing`.

## Vérifier le modèle

Dans « Administration », partie « Index et modèle », cliquez sur « Tester le modèle ». Le message « Le modèle local a répondu. » est suivi du nom du modèle et d'un mot de test.

Ce diagnostic vérifie seulement que le modèle de génération répond. Il ne mesure pas la qualité des réponses et ne teste pas le modèle de recherche `bge-m3`. Pour celui-ci, lancez une recherche dans l'écran « Recherche ».

## Sauvegarder et restaurer

```bash
scripts/sauvegarder.sh
scripts/restaurer.sh ~/sauvegardes/health-assistant-rag/<AAAAMMJJ-HHMMSS> --confirmer
```

- Sauvegardez avant toute mise à jour, quand aucune indexation n'est en cours.
- **La restauration remplace la base, les fichiers et l'index actuels.** Arrêtez l'application avant de la lancer. Le script vérifie l'arrêt à l'adresse `ASSISTANT_API_BASE_URL` : si l'API utilise un autre port, contrôlez-le vous-même.
- La restauration vérifie les empreintes, puis compare les décomptes à ceux de la sauvegarde.
- Les anciens dossiers sont gardés à côté, avec le suffixe `.avant-restauration-<horodatage>`. Supprimez-les après vérification, car ils contiennent encore les données remplacées.
- Le fichier `.env` n'est pas sauvegardé : conservez les secrets séparément, dans un endroit protégé.

Le contenu d'une sauvegarde et le test réel de restauration sont décrits dans [T18](t18.md#sauvegarde-et-restauration).

## Purger l'historique

La purge n'est **pas automatique**. Cette commande supprime les entrées plus anciennes que `HISTORY_RETENTION_DAYS` (30 jours par défaut), pour tous les comptes :

```bash
.venv/bin/python -m backend.models.purge
```

Pour la planifier chaque jour à 2 h 15 avec une sauvegarde, ajoutez cette ligne avec `crontab -e` sous le compte de service, en adaptant les chemins :

```bash
15 2 * * * cd /chemin/health-assistant-rag && .venv/bin/python -m backend.models.purge && scripts/sauvegarder.sh --destination /chemin/chiffre --rotation
```

L'option `--rotation` supprime les sauvegardes trop anciennes, afin qu'elles ne gardent pas l'historique plus longtemps que la base. Sous Windows, utilisez le Planificateur de tâches. Vérifiez après le premier passage que la tâche s'est exécutée.

## Mettre à jour

1. Prévenez les utilisateurs et arrêtez l'application avec `Ctrl+C`.
2. Faites une sauvegarde : `scripts/sauvegarder.sh`.
3. Récupérez la nouvelle version : `git switch main && git pull --ff-only`.
4. Comparez `.env.example` et votre `.env` pour repérer les nouvelles variables.
5. Relancez `scripts/installer.sh --corpus-dir ../corpus`. Les dépendances et la base sont mises à jour.
6. Démarrez avec `scripts/demarrer.sh`, puis vérifiez le modèle, le catalogue et une recherche.

En cas d'échec, revenez au commit précédent et restaurez la sauvegarde. Changer `EMBEDDING_MODEL` impose de reconstruire l'index dans un nouveau dossier `CHROMA_PERSIST_DIRECTORY`.

## Sécurité hors du poste local

La configuration livrée est faite pour un seul poste. Avant toute ouverture sur un réseau, suivez [T15](t15.md#protection-selon-lenvironnement), en particulier :

- placez un proxy HTTPS devant l'application, qui sert l'interface et l'API sur le même port, et n'exposez ni Ollama, ni PostgreSQL ;
- **limitez les tentatives de connexion et le nombre de requêtes sur le proxy**, car l'application ne le fait pas ;
- bloquez aussi `/docs`, `/redoc` et `/openapi.json`, accessibles sans compte ;
- utilisez `sslmode=verify-full` pour une base distante ;
- chiffrez le disque qui contient la base, les fichiers, l'index et les sauvegardes, et vérifiez-le ;
- limitez la lecture de `.env` au compte de service ;
- planifiez la purge et la rotation des sauvegardes.

Pour déconnecter tout le monde, par exemple après une fuite, changez `JWT_SECRET` et redémarrez l'API. L'application ne peut pas révoquer un seul jeton.

## Ce que l'interface ne permet pas

| Action | Situation réelle |
| --- | --- |
| Créer un compte | Ligne de commande uniquement. |
| Supprimer ou désactiver un compte | Aucune commande ni écran. |
| Changer ou réinitialiser un mot de passe | Aucune commande ni écran. La création refuse un email déjà utilisé. |
| Changer un rôle, lister les comptes | Aucune commande ni écran. |
| Supprimer définitivement un document ou une version | Impossible : une version peut seulement être retirée. |
| Supprimer un brouillon | Impossible : il reste dans la revue, invisible des lecteurs. |
| Remettre en service une version retirée | Impossible : déposer une nouvelle version. |
| Supprimer une entrée d'historique | Seule la purge par ancienneté existe. |
| Sauvegarder, restaurer, purger | Ligne de commande uniquement. |
| Changer le modèle ou les réglages | Fichier `.env`, puis redémarrage. |

Pour les comptes, une intervention directe dans PostgreSQL serait nécessaire. Elle n'est pas couverte par ce guide : faites une sauvegarde et demandez l'aide de l'équipe technique. Un compte qui a déposé ou validé un document ne peut pas être supprimé, car les versions le citent.

## Dépannage

L'interface affiche le message, pas le code. Le code figure dans la réponse de l'API, sous `detail.code`. La liste complète est dans le [dossier technique](dossier_technique.md#codes-derreur).

| Symptôme | Code | Cause | Action |
| --- | --- | --- | --- |
| « Erreur : compléter .env » au démarrage | — | Valeur obligatoire absente ou invalide. | Lire la ligne précédente, qui nomme la variable, puis corriger `.env`. |
| « l'API s'est arrêtée au démarrage » | — | Souvent, un autre programme utilise le port. | Lancer avec `API_PORT=8001`. |
| « Connexion impossible. Vérifiez que l'API est disponible. » | — | API arrêtée. | Relancer `scripts/demarrer.sh`. |
| « La connexion a échoué. » | `internal_error` (500) ou `authentication_unavailable` (503) | PostgreSQL arrêté, ou `JWT_SECRET` invalide. | Démarrer PostgreSQL (`sudo service postgresql start`), vérifier `.env`. |
| « Email ou mot de passe incorrect. » | `invalid_credentials` (401) | Compte inconnu ou mot de passe faux. | Vérifier l'email. Aucun changement de mot de passe n'est prévu. |
| « Session expirée. Reconnectez-vous. » | `not_authenticated` (401) | Jeton expiré ou `JWT_SECRET` modifié. | Se reconnecter. |
| « Rôle administrateur requis. » | `forbidden` (403) | Compte `user`. | Utiliser un compte `admin`. |
| « Ollama est indisponible. » | `ollama_unavailable` (503) | Service Ollama arrêté. | Démarrer Ollama, puis `ollama list`. |
| « Le modèle configuré doit être installé dans Ollama. » | `model_missing` (503) | Modèle absent. | `ollama pull qwen2.5:1.5b-instruct`. |
| « Configurer une URL Ollama locale et un modèle Qwen2.5 local. » | `model_configuration` (503) | Adresse non locale, modèle non pris en charge ou délai invalide. | Corriger les variables `OLLAMA_*`. |
| « Le modèle local n'a pas répondu dans le délai prévu. » | `ollama_timeout` (504) | Délai trop court. | `OLLAMA_TIMEOUT_SECONDS=300`, puis redémarrer. |
| « Le service IA a renvoyé une réponse invalide. » | `ollama_invalid_response` (502) | Sortie du modèle refusée par les contrôles. | Reformuler ou réduire la plage. La raison figure sur la ligne `appel_modele` du journal de l'API, avec le nombre de phrases retirées, sans aucun texte ([liste](t08.md#diagnostic-dun-refus)). Limite connue : [A3](recette_t17/bilan_anomalies.md). |
| « Impossible de calculer l’embedding de la question. » | `embedding_unavailable`, `embedding_model_missing` (503), `embedding_timeout` (504) | `bge-m3` absent ou Ollama arrêté. | `ollama pull bge-m3`. |
| « L’index de recherche est indisponible. » | `search_index_unavailable` (503) | Index illisible ou construit avec un autre modèle. | Vérifier `EMBEDDING_MODEL` et `CHROMA_PERSIST_DIRECTORY`, puis réconcilier. |
| « L’historique est indisponible. La réponse n’a pas été enregistrée. » | `history_unavailable` (503) | Écriture impossible dans PostgreSQL. | Vérifier PostgreSQL et l'espace disque. |
| Dépôt refusé, message sur le PDF | `invalid_pdf` (422) | Fichier trop gros, illisible, protégé ou sans texte. | Fournir un PDF avec du texte, de 25 Mio au plus. |
| « Le titre, l’organisme et la catégorie sont obligatoires. » | `invalid_metadata` (422) | Champ manquant ou date future. | Compléter le formulaire. |
| « Cette référence de catalogue existe déjà. » ou « Ce PDF existe déjà pour ce document » | `duplicate_document` (409) | Dépôt en double. | Utiliser « Nouvelle version » ou un autre fichier. |
| « La synchronisation de l'index a échoué » | `sync_status: failed` (200) | Ollama ou index indisponible pendant la validation. | [Réconcilier l'index](#réconcilier-lindex). |
| « Résultat inconnu. » | — | Connexion coupée pendant l'indexation. | Vérifier le statut avant de recommencer. |
