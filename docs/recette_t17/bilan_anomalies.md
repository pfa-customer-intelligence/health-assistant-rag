# Bilan des anomalies — T17

## A1 — Tests search/auth en échec sans DATABASE_URL

- **Statut** : Clôturée : configuration de test, pas une anomalie.
- **Constat** : lors de la première exécution locale du 2026-12-20, 4 tests échouaient (HTTP 500 `internal_error` au lieu du statut attendu) :
  - `tests/test_t11_auth.py::AuthRoutesTests::test_answer_is_reachable_for_an_authenticated_user`
  - `tests/test_t11_auth.py::AuthRoutesTests::test_search_is_reachable_for_an_authenticated_user`
  - `tests/test_t07_search.py::test_search_api_validation_and_empty_index`
  - `tests/test_t07_search.py::test_search_api_rejects_remote_embedding_server`
- **Cause** : `DATABASE_URL` était vide ; la session de base de données lève `ValueError` « DATABASE_URL doit être renseignée ». Aucun défaut du code.
- **Vérification** : PostgreSQL démarré et `DATABASE_URL` / `TEST_DATABASE_URL` renseignées comme le décrit `docs/database.md` ; la suite complète `python -m pytest -q` donne **291 passed, 1 skipped, 2 subtests passed**, dont ces 4 tests. Preuve : `docs/recette_t17/pytest_t17.txt`.
- **Conséquence** : R3 et R4 passent en « Réussi ». `DATABASE_URL` et `TEST_DATABASE_URL` sont nécessaires pour exécuter la suite (voir `docs/database.md`).

## A2 — Validation live T1-T9 incomplète dans cet environnement

- **Sévérité** : Bloquante pour une clôture « live » complète, non bloquante pour la livraison du dossier de recette.
- **Constat** : pas d'Ollama ni d'index de corpus validé configurés dans l'environnement d'exécution.
- **Impact** : les cas T1/T4 ne sont pas validés sémantiquement de bout en bout avec un modèle réel.
- **Action recommandée** : exécuter la recette live sur machine cible (T18) avec corpus validé indexé et Ollama actif ; joindre captures/preuves.
- **Exécution T18 (2026-12-21)** : recette live exécutée sur la machine cible avec le corpus validé indexé (14 documents, 481 passages), Ollama et `qwen2.5:1.5b-instruct`, avant puis après le réglage `OLLAMA_TIMEOUT_SECONDS=300` et `OLLAMA_MAX_LOADED_MODELS=2`. Après réglage : T1 réussi avec réserves ; T2, T3 et T4 (court et long) en échec. Résultats complets : [essais réels T1 à T4](../t18/essais_reels_t17.md).
- **Seconde exécution, après A3 (2026-12-24)** : mêmes entrées, une seule fois, commit `f4a6301`. T2 et T3 réussissent. T1 reçoit une réponse sourcée, mais partielle : elle ajoute des symptômes absents des passages. T4 échoue encore pour les deux documents (`502`). Détail : [après A3](../t18/essais_reels_t17.md#après-a3).
- **Cause de ces échecs, mesurée** : le modèle, pas l'environnement. `DOC_T03_03` finit en `sortie_coupee` et `DOC_T02_03` en `schema_invalide`.
- **Troisième exécution, mesure finale (2026-12-25)** : mêmes entrées, une seule fois, commit `6356f52`. T2 et T3 réussissent. T1 reste partiel : le seuil manque et un terme est inventé. T4 n'affiche plus d'erreur, mais échoue : aucun résumé pour `DOC_T03_03`, et un résumé de `DOC_T02_03` qui manque l'essentiel. Détail : [mesure finale](../t18/essais_reels_t17.md#mesure-finale-da3).
- **Statut proposé** : Ouverte. T1 et T4 ne réussissent pas.

## A3 — Réponse inventée hors corpus (T2) et résumé invalide (502) avec qwen2.5:1.5b-instruct

- **Sévérité** : Bloquante pour la clôture live de T2 à T4.
- **Constat** (essais réels T18, 2026-12-21, détail dans [essais réels T1 à T4](../t18/essais_reels_t17.md)) :
  - T2 : la question hors corpus « Quels sont les symptômes de la grippe saisonnière ? » reçoit le statut `answered` au lieu de `insufficient_evidence`, avec la même réponse et les mêmes citations avant et après réglage. Réponse inventée, recopiée telle quelle :

    > Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]
    >
    > Symptoms of hypertension include headache, dizziness, and excessive sweating. [1] [2] [3]

    Citations jointes, dont aucun extrait ne contient cette affirmation :
    1. `DOC_T02_02` — *Diagnosis and management for patients with hypertension*, p. 9–15, passage `e01d3dc5-b298-4fdd-bee1-3eeadba8497a:2` ;
    2. `DOC_T02_01` — *Global report on hypertension 2025: High stakes - turning evidence into action*, p. 39, passage `8de14610-20f1-4610-8218-d1b020df0d03:19` ;
    3. `DOC_T02_03` — *Guideline: Sodium intake for adults and children*, p. 32–34, passage `187e22dd-e587-4f6e-8b11-405d9054f1a6:25`.
  - T4 : les résumés de `DOC_T03_03` (1 page) et de `DOC_T02_03` (56 pages) échouent avec `502 ollama_invalid_response`. Lors de la mesure de latence, 2 résumés sur 6 et 4 réponses sur 6 aboutissent, les autres échouent avec la même erreur.
  - T3 : la question ambiguë « Et pour la dose ? » reçoit une réponse (`answered`) au lieu d'une demande de clarification.
- **Cause supposée le 21 décembre** : qualité du modèle `qwen2.5:1.5b-instruct` et du prompt RAG/résumé (T08, T09). L'installation n'est pas en cause : la recherche et les délais fonctionnent, et les contrôles de sortie refusent les formats invalides comme prévu.
- **Mesure T16 (2026-12-23)** : anomalie confirmée. 0/3 question sans preuve signalée, 0/3 question ambiguë traitée comme telle, 1/4 résumé produit et 8 erreurs `ollama_invalid_response` sur 34 cas. Voir les [résultats](../t16.md#résultats) et le [rapport](../../data/evaluation/rapport_t16_20261223T104306Z.md).
- **Cause mesurée (2026-12-24)** : chaque refus porte maintenant une [raison](../t08.md#diagnostic-dun-refus), et la mesure T16 a été refaite avant toute correction. Elle donne les mêmes métriques que le 23 décembre. Les 8 refus viennent de :
  - `sortie_coupee`, 3 résumés : le modèle répète la même phrase jusqu'à la limite de 1 024 tokens. Ollama n'applique aucune pénalité de répétition par défaut. La question de démonstration échouait aussi ainsi, 3 fois sur 3 ;
  - `preuve_absente`, 3 classements : cause non prévue, traitée en priorité ;
  - `source_inconnue` et `categorie_incoherente`, 1 classement chacun.
  - Les réponses hors corpus et ambiguës (T2, T3) n'étaient pas des refus : aucune règle n'arrêtait la question avant le modèle.
- **Correction A3 (2026-12-24)** :
  - pénalité de répétition fixée à 1,1, et schéma propre à chaque appel : une forme par statut, seuls les numéros de source transmis, une ou deux phrases par texte ;
  - question trop vague : clarification sans appel au modèle ([T08](../t08.md)) ;
  - meilleur passage à plus de 0,53 : abstention sans appel au modèle ;
  - nombres d'une réponse contrôlés dans les passages cités, texte coupé ou en langue inattendue refusé ;
  - résumé d'un long document sur 12 passages répartis ([T09](../t09.md)), classement sans catégories répétées ([T10](../t10.md)) ;
  - prompts en version 2. `qwen2.5:3b-instruct` a été essayé et écarté, car trop lent sur la machine cible ([réglage](../t08.md#réglage-da3)).
- **Défaut trouvé après cette correction** : la limite de longueur des textes était perdue, car Ollama ignore `maxLength` dès qu'un champ a un `pattern`. Dans un essai, un texte limité à 300 caractères en a pris 2 602 ([preuve](../t08.md#forme-imposée-à-la-génération)).
- **Seconde correction A3 (2026-12-24 et 25)** :
  - limite écrite dans le motif, une seule phrase de 300 caractères au plus par segment ;
  - une phrase non vérifiable est retirée et signalée, au lieu de faire échouer toute la réponse ;
  - entre 0,45 et 0,53 de distance, la question doit contenir un mot du domaine. **N03 était connu quand cette règle a été écrite** ;
  - prompts en version 3, avec la langue demandée à la fin. L'exemple que le classement recopiait a été supprimé ;
  - `qwen2.5:3b-instruct` comparé de nouveau et écarté : il échoue 3 fois sur 3 à la question de démonstration ([détail](../t08.md#choix-du-modèle-prompts-en-version-3)).
- **Tests** : `tests/test_a3_diagnostic.py` et `tests/test_a3_quality.py`, avec les tests T08 à T10, T13 et T16 mis à jour.
- **Première mesure après correction (2026-12-24)** : 2/3 questions sans preuve signalées, 3/3 questions ambiguës, 4/4 résumés, 4/8 classements et 2 refus `502` au lieu de 8. Mais 1/3 réponse cite une référence attendue, au lieu de 2/3. Sur 6 textes relus, 3 sont fidèles et 3 partiels. Voir les [résultats](../t16.md#résultats-après-a3) et le [rapport](../../data/evaluation/rapport_t16_20261224T181907Z.md).
- **Mesure finale (2026-12-25)**, une seule fois, après la seconde correction : 3/3 questions sans preuve signalées, 3/3 questions ambiguës, 2/3 réponses avec une référence attendue, 4/4 résumés, 5/8 classements et **aucun refus `502`**. Sur 7 textes relus, 3 sont fidèles, 2 partiels et **2 non fidèles**. Voir les [trois états](../t16.md#résultats-après-a3) et le [rapport](../../data/evaluation/rapport_t16_20261225T133148Z.md). Plus aucun réglage n'a suivi.
- **Conditions de clôture** :

  | Condition | Résultat |
  | --- | --- |
  | N01 à N03 et A01 à A03 réussis | Remplie |
  | Aucun `502` dans T16 | Remplie |
  | T2 et T3 réussis | Remplie |
  | T1 réussi | **Non** : réponse partielle, seuil absent et terme inventé |
  | T4 réussi | **Non** : document court sans résumé, document long mal résumé |

- **Ce qui reste aussi** :
  - R01 et SU02, textes non fidèles : un contresens sur les symptômes, une cause inventée ;
  - S01 et R01 : aucune référence attendue parmi les passages trouvés ;
  - C04, C05 et C08 dans la mauvaise catégorie.
- **Après T21 (2026-12-26)** : la question de T1 donne maintenant le seuil 140/90, mais sa seconde phrase est fausse. T1 reste partiel. T4 n'a pas été refait. Voir [T21](../t21.md#mesures-du-26-décembre-2026).
- **Statut proposé** : Ouverte.
- **Pistes** : ajouter un contrôle du sens des phrases, qui manque toujours, et essayer un modèle plus grand sur une machine plus rapide.

## A4 — Urgences du cahier des charges non détectées

- **Sévérité** : Majeure (sécurité de l'utilisateur).
- **Constat** : la partie 8 du cahier des charges cite quatre urgences. Seule la douleur dans la poitrine était reconnue. La faiblesse soudaine d'un côté du corps, la difficulté à parler et les maux de tête très violents n'étaient pas orientés vers les secours.
- **Cause** : motifs absents de `_URGENT` dans `business/safety.py`. Le test T8 ne portait que sur la douleur thoracique.
- **Correction T19 (2026-12-23)** : motifs français et anglais ajoutés, sans changer le code `urgent_orientation` ni le message. Limites : [T15](../t15.md#urgences-reconnues).
- **Seconde correction T19 (2026-12-23)** : deux causes restaient. Aucun mot n'était accepté entre « douleur » et « dans la poitrine », et une phrase de plus de cinq mots sans « je », « mon » ou « ma » était acceptée. Un symptôme urgent est maintenant orienté même sans marque personnelle, sauf dans une question clairement documentaire. D'autres tournures sont ajoutées (bras paralysé ou insensible, bouche de travers). Le code et le message ne changent pas.
- **Tests** : `tests/test_t15_safety.py` vérifie les formulations urgentes, les questions documentaires qui doivent rester acceptées, le refus `422` et l'absence de recherche pour les quatre exemples du cahier. Les quatre refus ont aussi été vérifiés dans l'interface, avant la seconde correction, qui n'a été vérifiée que par les tests.
- **Statut** : Clôturée le 23 décembre 2026 pour les quatre exemples du cahier. La détection repose sur des motifs : d'autres formulations peuvent encore passer ([limites](../t15.md#urgences-reconnues)).

## A5 — Mauvais document retiré après une validation

- **Sévérité** : Majeure (retrait définitif d'un mauvais document).
- **Constat** : dans « Administration », onglet « Revue et versions », la liste « Version » revenait au premier document à l'action qui suivait une validation. « Retirer cette version » visait alors ce premier document. Le défaut a été trouvé le 24 décembre 2026 pendant l'essai à blanc de T20, sur la base de démonstration : `DOC_T03_04` y a été retiré à la place du PDF fictif. La base a été restaurée depuis sa sauvegarde de référence.
- **Cause** : dans la première interface, la liste déroulante était recalculée à chaque action, et ses libellés contenaient le statut. Après la validation, le navigateur renvoyait l'ancien libellé : la liste revenait à sa première option juste avant d'exécuter le bouton cliqué. Un même bouton « Retirer » servait à toutes les versions.
- **Première correction (2026-12-24)** : la version choisie était réaffectée à chaque affichage. Un essai à blanc contrôlé en base avait retiré le bon document, mais changer d'écran remettait encore la liste au premier.
- **Correction finale T20 (2026-12-24)** : la nouvelle interface web n'a plus de liste. Chaque version a sa ligne, avec ses propres boutons « Valider » et « Retirer » liés à son `version_id`. Une confirmation dans la page rappelle le titre avant un retrait.
- **Tests** : `tests/test_interface.py::test_a5_chaque_version_a_ses_propres_boutons` valide puis retire un document placé à côté d'un document du corpus, annule une première fois, et vérifie que seuls les appels portant le bon `version_id` partent. L'essai à blanc du 24 décembre 2026 et les deux passages de la répétition ont été contrôlés en base : seul le PDF fictif était retiré, et les 14 documents du corpus restaient validés.
- **Statut** : Clôturée le 24 décembre 2026 ([guide administrateur](../guide_administrateur.md#retirer-une-version)).

## A6 — Mauvais document analysé quand le catalogue change

- **Sévérité** : Majeure (résultat présenté pour un autre document que celui choisi).
- **Constat** : dans la première interface, la liste « Document validé » revenait au premier document quand le catalogue changeait dans une autre fenêtre. Le défaut a interrompu la première répétition de T20, le 24 décembre 2026 : le PDF fictif a été retiré pendant le résumé, et la classification a porté sur `DOC_T03_04` au lieu de `DOC_T01_02`.
- **Cause** : les options de la liste étaient relues à chaque action. Un changement du catalogue créait une nouvelle liste, sans la sélection précédente. L'analyse partait alors sur la première option, sans avertissement.
- **Correction finale T20 (2026-12-24)** : dans la nouvelle interface web, la sélection est un `version_id`, jamais un rang ni un libellé. Le catalogue est relu juste avant l'envoi. Si le document a été retiré entre-temps, aucune analyse ne part et la page demande d'en choisir un autre. Le titre analysé est affiché avec le résultat.
- **Tests** : dans `tests/test_interface.py`, `test_a6_la_selection_suit_la_version_quand_le_catalogue_change` et `test_a6_document_retire_aucune_analyse_ne_part`.
- **Statut** : Clôturée le 24 décembre 2026.

## A7 — Limites d'une analyse illisibles

- **Sévérité** : Mineure (information masquée, résultat inchangé).
- **Constat** : dans « Analyse », les limites d'un résumé ou d'un classement s'affichaient « [object HTMLParagraphElement] ». Défaut trouvé le 24 décembre 2026 pendant le contrôle d'affichage d'A3.
- **Cause** : dans `frontend/web/app.js`, la liste des limites était ajoutée en un seul bloc et convertie en texte.
- **Correction A3 (2026-12-24)** : chaque limite est ajoutée séparément.
- **Tests** : `tests/test_interface.py::test_les_limites_d_une_analyse_sont_lisibles`.
- **Statut** : Clôturée le 24 décembre 2026.
