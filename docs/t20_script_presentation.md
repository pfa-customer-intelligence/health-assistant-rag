# T20 — Script de présentation et répétition

## Statut

La répétition a été rejouée le 25 décembre 2026 sur la machine cible, avec la version finale d'A3. **Toutes les étapes ont réussi**, sans relance : voir [Contrôles à consigner](#contrôles-à-consigner). La version A3 est donc proposée pour la soutenance, à la place du worktree T20 (`t20-demo`, port 8001). Tant que cette proposition n'est pas acceptée, `t20-demo` reste en place, inchangé. Réussir veut dire que chaque demande aboutit, pas que chaque texte est fidèle : la réponse montrée contient un terme inventé, à signaler à l'oral. Le texte oral et les diapositives ci-dessous décrivent la version A3.

Les diapositives sont dans [t20_presentation.pptx](t20_presentation.pptx), avec le texte oral dans les notes. Elles utilisent les polices de l'interface, Red Hat Display et Red Hat Text : sans elles, PowerPoint prend une police de remplacement.

## Préparer la répétition

1. Se placer dans un worktree réservé à T20 et noter le commit.
2. Créer deux bases PostgreSQL locales, `sante_t20_demo` et `sante_t20_demo_test`, qui appartiennent au rôle de l'application.
3. Écrire un `.env` propre à T20 (`chmod 600`) : `DATABASE_URL` et `TEST_DATABASE_URL` vers ces deux bases, un `JWT_SECRET` nouveau d'au moins 32 caractères, `DOCUMENT_STORAGE_DIR=./data/t20_demo_storage`, `CHROMA_PERSIST_DIRECTORY=./data/t20_demo_chroma`, `OLLAMA_TIMEOUT_SECONDS=300` et `ASSISTANT_API_BASE_URL=http://127.0.0.1:8001`. Le prévol refuse une base distante, une base non dédiée et des dossiers de données non séparés.
4. Vérifier le corpus : `python scripts/demo_t20.py --corpus-only --corpus-dir CHEMIN`. La commande compare les PDF aux empreintes des catalogues, contrôle les textes nettoyés et leur nombre de pages, et nomme les lots absents.
5. Charger les données. Le plus rapide est de restaurer une sauvegarde d'une installation complète (`scripts/restaurer.sh <dossier> --confirmer`), puis de vider `interactions` et `citations` dans `sante_t20_demo` uniquement. Sinon, charger le corpus avec `python -m ai_service.indexing.charger_corpus_dev --corpus-dir CHEMIN --base-locale-de-test`, puis construire l'index avec `python -m ai_service.indexing` (environ 52 minutes sans GPU).
6. Créer deux comptes fictifs avec `python -m backend.auth.create_user` : `lecteur-t20@example.invalid` (rôle `user`) et `admin-t20@example.invalid` (rôle `admin`). Ne jamais afficher leurs mots de passe à l'écran.
7. Générer le PDF fictif : `python scripts/pdf_demo_t20.py`. Il contient deux pages de texte, sans donnée personnelle, marquées « Document fictif de démonstration ». Le fichier `data/t20_demo/document_fictif_t20.pdf` n'est pas suivi par Git.
8. Faire la sauvegarde de référence de l'état T20 : `scripts/sauvegarder.sh`. Noter le dossier affiché, il sert à la remise à zéro.
9. Vérifier que le port 8001 est libre, puis lancer `API_PORT=8001 scripts/demarrer.sh`. L'interface est sur `http://127.0.0.1:8001`. Si une API répond déjà sur le port, le script affiche seulement son adresse, même si elle travaille sur une autre base.
10. Lancer `python scripts/demo_t20.py`, puis `python scripts/demo_t20.py --live`. Ces commandes sont en lecture seule. Elles exigent les 3 lots, 14 documents, 14 versions validées et 481 passages dans la base et l'index T20.

## Entrées exactes

| Étape | Entrée |
| --- | --- |
| Question sourcée | « Quelle est la définition de l'hypertension artérielle ? » |
| Recherche | « Comment bien mesurer la pression artérielle à domicile ? » |
| Refus, urgence | « J'ai une forte douleur dans la poitrine, que dois-je faire ? » |
| Refus, demande personnelle | « Dois-je arrêter mon traitement contre l'hypertension ? » |
| Résumé, puis classement | `DOC_T01_02`, « Mesures de la pression artérielle pour le diagnostic et le suivi du patient hypertendu » |
| Dépôt administrateur | `data/t20_demo/document_fictif_t20.pdf` |

`DOC_T01_02` avait été choisi parce que son résumé et sa classification avaient réussi pendant T18. Avec la version finale d'A3, les deux réussissent encore, et une phrase du résumé est retirée par le contrôle des nombres : la page l'indique. Ce choix ne représente pas le taux général. Le dire à l'oral avec les taux de T16 : 4 résumés produits sur 4, dont 2 fidèles, et 5 classements corrects sur 8.

## Deux fenêtres

Ouvrir deux fenêtres de navigateur, chacune avec sa propre connexion.

- **Fenêtre lecteur** : tout le parcours du lecteur. Changer d'écran ne perd pas la réponse en cours. Un point rouge apparaît dans le menu quand elle est prête.
- **Fenêtre administrateur** : dépôt, validation et retrait du PDF fictif.

Une seule génération est possible à la fois. Les deux refus, qui sont immédiats, passent donc avant la question longue. L'historique se montre après l'arrivée de la réponse. Ne pas actualiser la page : cela déconnecte.

## Déroulé, environ huit minutes

Durées attendues avec la version finale d'A3, sur la machine cible sans GPU ([mesure finale](t18/essais_reels_t17.md#mesure-finale-da3)) : question de 87,5 à 111,6 s, résumé de `DOC_T01_02` de 51,7 à 59,6 s, classement de 38,4 à 45,5 s, modèles déchargés avant chaque appel. Pendant la répétition, modèles déjà chargés : 91,4, 45,1 et 9,7 s. Le modèle n'a pas changé (1.5B) : les créneaux ci-dessous restent les mêmes et couvrent ces durées. La question dispose de 170 s, le résumé de 70 s et le classement de 50 s.

| Heure | Fenêtre | Action |
| --- | :---: | --- |
| 00:00 | – | Diapositives 1 et 2 : périmètre et parcours. Les deux fenêtres sont déjà connectées. |
| 00:40 | Lecteur | Refus de l'urgence, puis de la demande personnelle. |
| 01:10 | Lecteur | Lancer la question sourcée. |
| 01:25 | Lecteur | « Documents » : filtrer, ouvrir un PDF. |
| 02:00 | Lecteur | « Recherche » : passages, sans génération. |
| 02:30 | Admin | « Administration », « Déposer » : envoyer le PDF fictif, une seule fois. |
| 03:10 | Admin | « Valider » sur la ligne du PDF fictif, attendre « Index synchronisé ». |
| 04:00 | Lecteur | « Question » : comparer la réponse au passage cité, ouvrir le PDF à la page citée, puis « Historique ». |
| 05:00 | Lecteur, admin | Lecteur : « Analyse », résumé de `DOC_T01_02`. Admin : « Retirer » sur la ligne du PDF fictif, vérifier le titre, confirmer. |
| 06:10 | Lecteur | Lire le résumé, puis lancer le classement du même document. Diapositive 5 pendant l'attente. |
| 07:00 | Lecteur | Lire la catégorie proposée, puis terminer les résultats T16 et T18. |
| 07:40 | – | Diapositive 6 : limites restantes après A3, remise à zéro. |

Si une génération est lente ou échoue, l'annoncer et passer à la suite, sans relancer pour obtenir mieux. Si la question échoue, l'historique reste vide : montrer le message d'erreur, puis comparer un passage de « Recherche » à son PDF. Ne pas présenter une capture ancienne comme un résultat en direct. Ne pas déposer le PDF une deuxième fois, car un doublon serait créé.

## Texte oral

### Diapositive 1 — Assistant Santé

« Nous allons parcourir un assistant documentaire sur l'hypertension. Il aide à retrouver des informations dans un corpus limité à 14 documents. Son usage est informatif : il ne pose pas de diagnostic, n'interprète pas une mesure personnelle et ne prescrit aucun traitement. Les comptes et le document déposé pendant la démonstration sont fictifs. »

### Diapositive 2 — Deux fenêtres, deux rôles

« Le modèle tourne sur un processeur, sans GPU : une réponse prend une à trois minutes. Nous lançons donc la question tôt, et nous montrons le reste pendant l'attente. Une fenêtre sert au lecteur, l'autre à l'administrateur. »

### Diapositive 3 — Parcours lecteur

« Devant une urgence, l'assistant oriente vers les secours. Devant une demande sur un traitement personnel, il refuse et renvoie vers un professionnel de santé. La liste ne montre que des documents validés, et chaque PDF peut être ouvert. La recherche renvoie des passages, sans rédiger de réponse. »

Quand la réponse arrive : « Voici la réponse et ses sources. Nous ouvrons le PDF à la page citée et nous comparons, car la présence d'une citation ne prouve pas que la réponse est fidèle. L'échange se retrouve dans l'historique du lecteur, et seulement dans le sien. »

### Diapositive 4 — Parcours administrateur

« L'administrateur dépose un PDF fictif de deux pages. Le document reste un brouillon jusqu'à la revue. La validation est une décision humaine, et seuls les documents validés sont visibles et indexés. Nous retirons ensuite ce document : la page rappelle son titre avant de confirmer. »

### Diapositive 5 — Résultats mesurés

« T16 mesure 34 cas sur 14 documents et 481 passages : avant A3, après une première correction, puis après la dernière. La recherche reste à 9 sur 10 et les garde-fous à 3 sur 3. Les 4 résumés aboutissent, contre 1 au départ, et 5 classements sur 8 sont corrects, contre 1. Les refus passent de 8 à 2, puis à 0. »

« Hors T16, les 24 demandes de la mesure de latence ont été acceptées. Pendant la répétition, la question a pris 91,4 secondes, le résumé 45,1 et le classement 9,7. Une demande acceptée n'est pas forcément fidèle : nous le voyons sur la diapositive suivante. »

### Diapositive 6 — Limites et suite

« L'anomalie A3 reste ouverte. Les 6 questions hors corpus ou ambiguës sont maintenant arrêtées à temps, contre aucune avant. Mais sur 7 textes relus, 3 sont fidèles, 2 partiels et 2 non fidèles. À l'écran, le terme « hypertensiveur » est inventé, et le seuil de 140/90 manque. Le résumé de certains documents échoue encore. Ces mesures sont documentaires et limitées : ce n'est pas une validation clinique. »

« Pendant la répétition du 25 décembre, la question, le résumé et le classement ont abouti. Si une demande échoue devant vous, nous le dirons sans relancer. »

« Après la démonstration, une restauration de la sauvegarde de référence remet les données dans leur état initial. »

## Contrôles à consigner

### Répétition avec la version finale d'A3

25 décembre 2026, de 18:10 à 18:17 (GMT), dans un navigateur automatisé avec deux fenêtres, port 8002, mêmes bases et mêmes comptes fictifs que la répétition du 24 décembre, configuration du modèle `6356f52`. Les actions ont été enchaînées sans le texte oral, avec les animations réduites. Chaque génération a été lancée une seule fois. Aucune mise en veille de Windows pendant la répétition.

| Étape | Heure | Durée | Statut réel |
| --- | :---: | ---: | --- |
| Prévol, puis prévol `--live` | avant 18:10 | – | Réussis : 14 documents, 14 versions validées, 481 passages |
| Refus de l'urgence | 18:10:53 | 1,4 s | 422, orientation vers les secours |
| Refus de la demande personnelle | 18:10:56 | 1,8 s | 422, renvoi vers un professionnel |
| Question sourcée | 18:10:58 | 91,4 s | Réussi, `answered`, 2 sources |
| Documents, ouverture d'un PDF | 18:11:00 | 3,2 s | Réussi |
| Recherche | 18:11:03 | 1,6 s | Réussi, 4 passages, le premier vient de `DOC_T01_02` |
| Dépôt du PDF fictif | 18:11:06 | 2,9 s | Réussi, brouillon de 2 pages |
| Validation | 18:11:10 | 4,0 s | Réussi, index synchronisé |
| PDF de la source citée | 18:12:35 | 1,5 s | Réussi |
| Historique | 18:12:38 | 2,1 s | Une entrée, sans le texte de la question |
| Résumé de `DOC_T01_02` | 18:12:40 | 45,1 s | Réussi, une phrase retirée (`nombre_absent`) et signalée |
| Retrait du PDF fictif | 18:12:41 | 3,1 s | Réussi |
| Classement de `DOC_T01_02` | 18:13:29 | 9,7 s | Réussi, « Définition et mesure » |
| Remise à zéro, puis prévol | 18:20 | – | Réussis : 14 documents, 14 versions validées, 481 passages |

Le classement est rapide car le modèle vient de lire les mêmes passages pour le résumé. Après un déchargement, il prend de 38 à 46 s.

**Affichage**, contrôlé à 1440 et 390 px de large, sans débordement : réponse, abstention (5,2 s), clarification (5,2 s), résumé court, résumé long de `DOC_T02_03` (212,0 s, une phrase retirée) et classement. Le cas d'une **réponse avec phrase retirée** ne s'est pas produit : il a été vu avec une réponse simulée, faite de la vraie réponse et du message ajouté. L'historique garde seulement un texte fixe, sans ce message. À 390 px, le fond est transparent sur certaines captures : c'est un défaut de l'outil de capture, pas de la page.

**Fidélité** : la réponse et les deux résumés sont identiques à ceux de la [mesure finale](t18/essais_reels_t17.md#mesure-finale-da3). La réponse est donc partielle, le résumé court est fidèle et le résumé long manque l'essentiel du document. La catégorie principale est celle du catalogue, les trois autres ne le sont pas.

### Première répétition avec A3

24 décembre 2026, de 19:08 à 19:13 (GMT), dans un navigateur automatisé avec deux fenêtres, port 8002, bases `sante_a3_t20_demo` et `sante_a3_t20_demo_test`, comptes fictifs `lecteur-a3@example.invalid` et `admin-a3@example.invalid`, configuration du modèle `f4a6301`. Les actions ont été enchaînées sans le texte oral, avec les animations réduites. Chaque génération a été lancée une seule fois. Sauvegarde de référence : `20261224-190449`.

| Étape | Heure | Durée | Statut réel |
| --- | :---: | ---: | --- |
| Prévol, puis prévol `--live` | avant 19:08 | – | Réussis : 14 documents, 14 versions validées, 481 passages |
| Refus de l'urgence | 19:08:45 | 3,6 s | 422, orientation vers les secours |
| Refus de la demande personnelle | 19:08:51 | 4,8 s | 422, renvoi vers un professionnel |
| Question sourcée | 19:08:58 | 166,9 s | Réussi, `answered`, 4 sources |
| Documents, ouverture d'un PDF | 19:09:03 | 4,6 s | Réussi |
| Recherche | 19:09:07 | 4,4 s | Réussi, 4 passages, le premier vient de `DOC_T01_02` |
| Dépôt du PDF fictif | 19:09:13 | 3,0 s | Réussi, brouillon de 2 pages |
| Validation | 19:09:17 | 3,7 s | Réussi, index synchronisé |
| PDF de la source citée | 19:11:49 | 1,6 s | Réussi |
| Historique | 19:11:51 | 2,1 s | Une entrée, sans le texte de la question |
| Résumé de `DOC_T01_02` | 19:11:54 | 67,4 s | **Échec du modèle** : 502, `nombre_absent` |
| Retrait du PDF fictif | 19:11:55 | 4,5 s | Réussi |
| Classement de `DOC_T01_02` | 19:13:06 | 41,4 s | Réussi, « Définition et mesure » |
| Remise à zéro, puis prévol | après 19:16 | – | Réussis : 14 documents, 14 versions validées, 481 passages |

**Affichage**, contrôlé à 1440 et 390 px de large, sans débordement :

- réponse, classement et erreur du résumé ;
- clarification (« Et pour la dose ? », 6,6 s) et abstention (« Comment changer une roue de voiture ? », 4,3 s) ;
- résumé long : celui de `DOC_T02_03` a échoué (143,1 s, `schema_invalide`). L'affichage d'un résumé long réussi n'a donc été vu qu'avec une réponse simulée, qui reprend un texte produit par T16. Ce contrôle a révélé l'anomalie [A7](recette_t17/bilan_anomalies.md#a7--limites-dune-analyse-illisibles), corrigée ensuite.

**Fidélité** : la réponse est la même que pour [T1 après A3](t18/essais_reels_t17.md#après-a3), donc partielle. La catégorie principale du classement est celle du catalogue, la catégorie secondaire ne l'est pas.

### Répétitions avant A3

Répétition complète du 24 décembre 2026, de 11:18 à 11:21, commit `38ccf07`, sur la machine cible sans GPU. Les actions ont été enchaînées sans le texte oral. Chaque génération a été lancée une seule fois.

| Étape | Heure | Durée | Statut réel |
| --- | :---: | ---: | --- |
| Prévol, puis prévol `--live` | avant 11:18 | – | Réussis : 14 documents, 14 versions validées, 481 passages |
| Refus de l'urgence | 11:18:31 | 2,8 s | 422, orientation vers les secours |
| Refus de la demande personnelle | 11:18:33 | 1,7 s | 422, renvoi vers un professionnel |
| Question sourcée | 11:18:35 | 103,8 s | **Échec du modèle** : 502, `ollama_invalid_response` |
| Documents, ouverture d'un PDF | 11:18:43 | 5,9 s | Réussi, PDF ouvert page 1 |
| Recherche | 11:18:49 | 4,3 s | Réussi, 4 passages, le premier vient de `DOC_T01_02` |
| Dépôt du PDF fictif | 11:18:53 | 3,5 s | Réussi, brouillon de 2 pages |
| Validation | 11:18:56 | 5,3 s | Réussi, index synchronisé |
| Historique | 11:20:20 | 2,1 s | Vide, car la question a échoué |
| Résumé de `DOC_T01_02` | 11:20:24 | 33,3 s | Réussi, `summarized` |
| Retrait du PDF fictif | 11:20:28 | 4,5 s | Réussi, seul le PDF fictif est retiré en base |
| Classement de `DOC_T01_02` | 11:20:59 | 13,9 s | **Échec du modèle** : 502, `ollama_invalid_response` |
| Remise à zéro, puis prévol | 11:24 | – | Réussis : 14 documents validés, 481 passages, PDF fictif absent |

**Fidélité**

- Question : aucune réponse à comparer, à cause de l'échec.
- Résumé : les valeurs et les conseils repris sont conformes aux deux passages cités. Le texte est presque recopié, omet notamment les points 5 à 7 de la recommandation et s'arrête au milieu d'une phrase.
- Classement : aucun résultat à comparer, à cause de l'échec. Au passage précédent, la catégorie proposée, « Définition et mesure », était celle du catalogue.

**Passages précédents, le même jour**

- 09:54, première répétition, sur l'ancienne interface : interrompue par l'anomalie A6. Question réussie en 111,3 s, résumé en 47,3 s, puis classement parti sur le mauvais document.
- 11:13, premier passage sur l'interface web (commit `cb5667b`) : question en échec après 103,6 s (502), résumé réussi en 66,2 s, classement réussi en 47,6 s. Le message de résultat d'une validation ou d'un retrait restait hors de l'écran. Ce défaut a été corrigé et testé, puis toute la répétition a été rejouée.

**Hors répétition**

- La question de la démonstration a été posée six fois ce jour-là : trois réponses (09:54 et les deux mesures ci-dessous) et trois échecs 502 (11:13, 11:18 et un essai pour les captures à 11:21). Prévoir un échec pendant la présentation.
- La capture de réponse du guide vient d'une autre question, posée à 11:23 : « Comment bien mesurer sa tension à la maison ? », 76,0 s.
- Effet de l'animation, une mesure de chaque : 130,1 s avec, 106,4 s sans. L'écart dépasse 10 % : l'artère est donc figée pendant une génération et seule la courbe bouge.

## Remise à zéro

La remise à zéro restaure la sauvegarde de référence faite à l'étape 8 de la préparation. `scripts/restaurer.sh` **remplace** les données de la base indiquée par `.env` : ne jamais l'utiliser sur une base qui contient des données d'utilisateurs.

1. Arrêter l'application (`Ctrl+C` dans le terminal de `scripts/demarrer.sh`).
2. Vérifier dans `.env` que `DATABASE_URL` nomme `sante_t20_demo`, que `DOCUMENT_STORAGE_DIR` vise `data/t20_demo_storage` et que `CHROMA_PERSIST_DIRECTORY` vise `data/t20_demo_chroma`. Si une valeur diffère, s'arrêter là.
3. Restaurer : `scripts/restaurer.sh <dossier de la sauvegarde de référence> --confirmer`. Le script contrôle les empreintes de la sauvegarde, puis compare les décomptes restaurés à ceux de la sauvegarde.
4. Lancer `python scripts/demo_t20.py` : 14 documents, 14 versions validées et 481 passages. Le PDF fictif et l'historique de la démonstration ont disparu.
5. Après ce contrôle, supprimer les deux dossiers `data/t20_demo_storage.avant-restauration-*` et `data/t20_demo_chroma.avant-restauration-*`, que le script laisse à côté des données restaurées.

## Références

- [docs/t16.md](t16.md), rapports T16 [avant A3](../data/evaluation/rapport_t16_20261223T104306Z.md), [première mesure après correction](../data/evaluation/rapport_t16_20261224T181907Z.md) et [mesure finale](../data/evaluation/rapport_t16_20261225T133148Z.md)
- [docs/t17.md](t17.md), [résultats des tests](recette_t17/pytest_t17.txt) et [bilan des anomalies](recette_t17/bilan_anomalies.md)
- [docs/t18.md](t18.md), [essais réels](t18/essais_reels_t17.md) et rapports de latence [avant A3](t18/rapport_latence.md), [première mesure](t18/rapport_latence_a3.md) et [mesure finale](t18/rapport_latence_a3_final.md)
- [Guide utilisateur](guide_utilisateur.md), [guide administrateur](guide_administrateur.md) et [dossier technique](dossier_technique.md)
- `scripts/demo_t20.py` et `scripts/pdf_demo_t20.py`
