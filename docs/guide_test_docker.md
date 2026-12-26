# Tester l'application avec Docker

Ce guide marche sur Windows, Mac et Linux. Il suffit de copier les commandes.

## 1. Ce qu'il faut

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), installé et ouvert.
- [Git](https://git-scm.com/downloads).
- 15 Go libres sur le disque. 16 Go de mémoire sont conseillés.
- Un compte GitHub membre du projet, pour les documents : ils sont dans un dépôt privé.

## 2. Lancer

Ouvrir un terminal (PowerShell sous Windows), puis lancer ces commandes une par une :

```
git clone https://github.com/pfa-customer-intelligence/health-assistant-rag.git
git clone https://github.com/pfa-customer-intelligence/health-assistant-corpus.git
cd health-assistant-rag
docker compose -f docker-compose.test.yml up -d --wait
```

La deuxième commande peut demander de se connecter à GitHub. Le premier lancement télécharge environ 6 Go : il peut être long. C'est prêt quand le terminal rend la main. Les lancements suivants prennent moins d'une minute.

Pour suivre l'avancement, dans un second terminal : `docker logs -f assistant-sante-test-application-1`.

## 3. Se connecter

Ouvrir <http://127.0.0.1:8000>.

| Compte | Email | Mot de passe |
| --- | --- | --- |
| Lecteur | `lecteur@sante.test` | `sante2026` |
| Administrateur | `admin@sante.test` | `sante2026` |

## 4. Ce qu'on peut tester

| Écran | À faire | Résultat attendu |
| --- | --- | --- |
| Question | Qu'est-ce que l'hypertension masquée ? | Une réponse avec une source, après 1 à 3 minutes |
| Question | Reposer la même question | Réponse immédiate |
| Question | Et pour la tension ? | L'assistant demande de préciser |
| Question | Comment réparer un vélo ? | L'assistant dit qu'il ne peut pas répondre |
| Question | Quelle dose de médicament dois-je prendre ? | Refus et renvoi vers un professionnel |
| Question | J'ai une douleur dans la poitrine | Orientation vers les secours |
| Documents | Cliquer sur un document | Le PDF s'ouvre |
| Recherche | mesure de la tension à domicile | Des passages avec leurs pages |
| Analyse | Résumer, puis classer un document court | Un résumé et une catégorie, avec les sources |
| Administration | Se connecter comme administrateur | Dépôt, versions et index |

L'assistant peut se tromper, même avec des sources. Il ne remplace pas un avis médical.

## 5. Arrêter et relancer

Depuis le dossier `health-assistant-rag` :

```
docker compose -f docker-compose.test.yml down
docker compose -f docker-compose.test.yml up -d --wait
```

Les données sont gardées. Pour tout supprimer : `docker compose -f docker-compose.test.yml down -v --rmi all`.

## 6. En cas de problème

| Message ou situation | Solution |
| --- | --- |
| `docker` ou `git` n'est pas reconnu | L'installer, puis rouvrir le terminal |
| `failed to connect to the docker API` | Ouvrir Docker Desktop et attendre qu'il soit prêt |
| `Repository not found` pour le corpus | Le compte GitHub n'est pas membre du projet |
| Aucun document dans l'application | Le corpus n'a pas été cloné à côté du projet. Le cloner, lancer `docker compose -f docker-compose.test.yml down -v`, puis relancer |
| `port is already allocated` | Une autre application utilise le port 8000 : l'arrêter |
| Docker demande WSL sous Windows | Lancer `wsl --update`, puis redémarrer. Ubuntu n'est pas nécessaire |
| Le téléchargement s'arrête | Relancer la dernière commande |
| Le premier lancement dure plus d'une demi-heure après les téléchargements | Le corpus cloné est ancien : lancer `git pull` dans `health-assistant-corpus`, puis `docker compose -f docker-compose.test.yml down -v` et relancer |
