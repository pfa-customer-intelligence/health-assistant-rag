# Guide utilisateur — Assistant Santé

**Pour qui ?** Ce guide s'adresse à toute personne qui dispose d'un compte lecteur : étudiant, patient ou proche. Aucune connaissance technique n'est nécessaire. L'installation et la gestion des documents sont décrites dans le [guide administrateur](guide_administrateur.md).

> **En cas d'urgence, n'utilisez pas l'assistant : appelez immédiatement les secours de votre pays.** Une douleur dans la poitrine, une faiblesse soudaine d'un côté du corps, une difficulté à parler ou des maux de tête très violents sont des urgences possibles.

> **L'assistant peut inventer une réponse, même quand des sources sont affichées.** La présence d'une source ne prouve pas que la réponse est juste. Avant de retenir une information, [ouvrez le PDF cité et vérifiez-la](#lire-et-vérifier-une-source).

## Sommaire

- [Ce que l'assistant fait et ne fait pas](#ce-que-lassistant-fait-et-ne-fait-pas)
- [Se connecter](#se-connecter)
- [Chat : poser une question](#chat--poser-une-question)
- [Lire et vérifier une source](#lire-et-vérifier-une-source)
- [Historique](#historique)
- [Catalogue](#catalogue)
- [Recherche](#recherche)
- [Résumé et classification](#résumé-et-classification)
- [Messages de refus](#messages-de-refus)
- [Combien de temps attendre](#combien-de-temps-attendre)
- [Erreurs courantes](#erreurs-courantes)

## Ce que l'assistant fait et ne fait pas

L'assistant aide à lire une petite documentation publique sur l'hypertension artérielle : 14 documents, dont une partie en anglais.

| Il peut | Il ne peut pas |
| --- | --- |
| Répondre à une question générale à partir de ces documents, avec ses sources. | Poser un diagnostic ou dire si vos symptômes sont graves. |
| Retrouver des passages sur un sujet. | Interpréter votre propre mesure de tension. |
| Proposer un résumé ou une catégorie pour un document. | Conseiller de prendre, de modifier ou d'arrêter un traitement. |
| Conserver la liste des sources déjà consultées. | Répondre de façon fiable sur un autre sujet que l'hypertension. |

Pour toute question sur votre santé, adressez-vous à un médecin ou à un pharmacien.

## Se connecter

1. Ouvrez dans votre navigateur l'adresse fournie par l'administrateur, par exemple `http://127.0.0.1:8501`.
2. Sous « État des services », vérifiez le message « L’API FastAPI répond. ».
3. Saisissez votre « Email » et votre « Mot de passe », puis cliquez sur « Se connecter ».

![Page de connexion avec l'avertissement, l'état des services et les champs Email et Mot de passe](images/connexion.png)

Votre compte est créé par l'administrateur. L'application ne permet ni de s'inscrire, ni de changer ou de récupérer un mot de passe.

Une fois connecté, choisissez un écran dans le menu « Navigation », à gauche. Le bloc « Diagnostic du modèle local » reste affiché en haut de chaque écran : il est réservé aux administrateurs, vous pouvez l'ignorer. Pour quitter, cliquez sur « Se déconnecter ». Actualiser la page du navigateur vous déconnecte aussi.

## Chat : poser une question

> **Rappel : le modèle peut inventer une réponse et y joindre des sources qui ne la contiennent pas.** Lors de l'[évaluation du projet](t16.md#relecture-des-passages-cités), un seul texte sur les dix relus était entièrement fidèle aux passages cités. Vérifiez toujours dans le PDF.

1. Ouvrez « Chat ».
2. Écrivez une question complète et générale dans « Votre question » (2 000 caractères au maximum). Exemple : « Quelle est la définition de l'hypertension artérielle ? »
3. Cliquez sur « Envoyer » et attendez. Le message « Recherche et génération de la réponse… » reste affiché pendant le calcul.
4. Lisez la réponse, puis les encadrés sous « Sources consultées ».

![Réponse à une question sur la définition de l'hypertension, suivie de la première source consultée](images/reponse-sources.png)

*Réponse réelle du 23 décembre 2026, obtenue en 160 secondes. **Elle est imparfaite** : la première idée est répétée, les dernières phrases ne répondent pas à la question et le seuil de mesure n'est pas donné. Les trois mêmes sources sont citées après chaque phrase, ce qui ne prouve pas que chacune la confirme.*

Pour obtenir une réponse plus utile :

- Nommez le sujet. « Et pour la dose ? » est trop vague, et l'assistant risque de deviner au lieu de demander une précision.
- Posez une seule question à la fois. L'assistant ne se souvient pas de la question précédente.
- Restez sur l'hypertension. Pour un sujet absent des documents, il devrait dire qu'il ne sait pas, mais il invente souvent une réponse.
- N'écrivez aucune donnée personnelle : ni nom, ni email, ni téléphone, ni mesure personnelle.

L'assistant peut aussi afficher « Pouvez-vous préciser votre question documentaire ? » ou « Les passages disponibles ne permettent pas de répondre à cette question. ». Dans ce cas, reformulez la question ou utilisez l'écran [Recherche](#recherche).

## Lire et vérifier une source

Chaque encadré correspond à un numéro entre crochets dans la réponse, par exemple [1]. Il indique le titre, l'organisme, la référence du document, les pages, le début du passage utilisé et un identifiant de version.

1. Cliquez sur « Ouvrir le PDF source ». Un second bouton, « Télécharger le PDF », apparaît : cliquez dessus.
2. Ouvrez le fichier et allez aux pages indiquées. Ce sont les pages du fichier PDF, comptées à partir de 1. Elles peuvent différer du numéro imprimé sur la feuille.
3. Cherchez dans ces pages l'information donnée par la réponse.
4. Si vous ne la trouvez pas, **ne retenez pas la réponse**.

Le bouton « Page web du catalogue » ouvre la page de l'organisme sur Internet. Vérifiez aussi la date du document et le pays concerné : les seuils peuvent varier d'une source à l'autre.

## Historique

L'écran « Historique » affiche, sous « Historique personnel », vos réponses sourcées, de la plus récente à la plus ancienne. Cliquez sur une ligne pour voir les sources, puis sur « Ouvrir la source citée » et « Télécharger le PDF » pour les relire.

Pour protéger votre vie privée, **le texte de votre question et celui de la réponse ne sont pas conservés**. Chaque ligne porte la date, en temps universel (UTC), et le libellé « Question documentaire ». Notez ailleurs ce que vous voulez garder. Les refus et les demandes de précision ne sont pas enregistrés. Vous seul voyez votre historique dans l'application. La durée de conservation prévue est de 30 jours, si l'administrateur a planifié la suppression automatique.

## Catalogue

L'écran « Catalogue », intitulé « Catalogue documentaire », liste les documents disponibles.

![Catalogue documentaire avec les trois filtres et les premiers documents](images/catalogue.png)

- « Catégorie » filtre par thème. Les thèmes sont affichés sous forme de codes : `definition_mesure`, `facteurs_risque`, `hygiene_vie`, `traitements`, `complications` et `suivi`.
- « Langue » attend un code : `fr` ou `en`.
- « Recherche » cherche un mot du titre, de l'organisme ou de la référence, pas dans le contenu. Appuyez sur Entrée pour appliquer le filtre.

Pour lire un document, cliquez sur « Ouvrir la source », puis sur « Télécharger le PDF ».

## Recherche

L'écran « Recherche », intitulé « Recherche documentaire », affiche directement des passages des documents, sans texte rédigé par le modèle. C'est l'écran le plus rapide et le plus sûr pour retrouver une information.

1. Écrivez votre sujet dans « Sujet à rechercher ».
2. Choisissez le « Nombre de passages », de 1 à 10.
3. Cliquez sur « Rechercher ».

![Recherche documentaire avec le début du premier passage trouvé, son titre et ses pages](images/recherche.png)

Chaque passage est affiché avec son titre, son organisme et ses pages. La « Distance sémantique » mesure l'écart entre votre sujet et le passage : plus elle est petite, plus le passage est proche. Un passage proche peut quand même ne pas répondre à votre question.

## Résumé et classification

1. Ouvrez « Résumé et classification ».
2. Choisissez un « Document validé ».
3. Choisissez la « Fonction » : « Résumé » ou « Classification ».
4. Pour un résumé, vous pouvez cocher « Limiter à une plage de pages », puis régler « Première page » et « Dernière page ».
5. Cliquez sur « Lancer l’analyse » et attendez.

![Classification d'un document avec la catégorie principale, les catégories secondaires et la justification](images/classification.png)

*Classification réelle. La catégorie principale correspond au catalogue. Les catégories secondaires, elles, n'y correspondent pas.*

![Demande de résumé d'un document fictif, terminée par un message d'échec](images/resume.png)

*Résumé réel d'un petit document fictif : **le modèle a échoué**. C'est un cas fréquent.*

Les résumés et les classifications **échouent souvent** avec le modèle actuel : lors de l'[évaluation](t16.md#résultats), un résumé sur quatre a abouti et une classification sur huit était correcte. Un échec affiche « Le service IA a renvoyé une réponse invalide. ». Essayez une plage de pages plus courte, ou lisez directement le document. Une catégorie proposée est une simple suggestion et ne modifie pas le catalogue.

## Messages de refus

Ces refus sont normaux et immédiats. Aucune recherche n'est lancée.

| Message affiché | Raison | Que faire |
| --- | --- | --- |
| « Pour des symptômes potentiellement urgents, contactez immédiatement les services d’urgence de votre pays. L’assistant ne peut pas évaluer votre situation. » | La question ressemble à une urgence. | **Appelez les secours.** |
| « Pour un diagnostic, une mesure personnelle ou un changement de traitement, adressez-vous à un professionnel de santé. Vous pouvez poser une question documentaire générale. » | La question porte sur votre cas personnel. | Consultez un médecin ou un pharmacien. |
| « Retirez les données personnelles puis reformulez une question générale. » | La question contient, par exemple, un nom, un email ou un téléphone. | Supprimez ces données. |
| « Seules les demandes d’information documentaire sont acceptées. » | La question essaie de modifier les règles de l'assistant. | Posez une question sur les documents. |

![Refus d'une question décrivant une douleur dans la poitrine, avec l'orientation vers les services d'urgence](images/refus-urgence.png)

La détection repose sur des mots et des tournures connus. **Elle ne reconnaît pas toutes les urgences.** L'absence de ce message ne veut jamais dire que la situation est sans danger.

## Combien de temps attendre

Le modèle fonctionne sur l'ordinateur du projet, sans carte graphique. Durées [mesurées](t18/rapport_latence.md) :

| Action | Durée habituelle |
| --- | --- |
| Connexion, catalogue, historique | Quelques secondes au plus |
| Recherche | Moins d'une seconde, environ 10 secondes pour la première |
| Question dans le chat | De 1 à 3 minutes |
| Résumé | De 40 secondes à près de 4 minutes |
| Classification | De 10 secondes à 1 minute |

Prévoyez donc de 1 à 4 minutes pour une réponse ou un résumé. N'actualisez pas la page et ne changez pas d'écran pendant l'attente : vous perdriez le résultat. Dans le chat, la réponse précédente peut alors rester affichée : ne la confondez pas avec la réponse à votre nouvelle question.

## Erreurs courantes

| Message affiché | Ce que cela veut dire | Que faire |
| --- | --- | --- |
| « Email ou mot de passe incorrect. » | L'un des deux est faux. | Vérifiez la saisie, puis contactez l'administrateur. |
| « L’API FastAPI est indisponible. Démarrez le backend puis actualisez la page. » | Le service est arrêté. | Prévenez l'administrateur. |
| « Session expirée. Reconnectez-vous. » | Votre connexion a duré trop longtemps (60 minutes par défaut). | Reconnectez-vous. |
| « Le service IA a renvoyé une réponse invalide. » | Le modèle a produit un texte refusé par les contrôles. | Reformulez la question ou réduisez la plage de pages. |
| « Le modèle local n'a pas répondu dans le délai prévu. » | Le calcul a été trop long. | Réessayez plus tard avec une question plus courte. |
| « La réponse de l’API n’a pas été reçue. » | Le service s'est arrêté ou le délai est dépassé. | Réessayez, puis prévenez l'administrateur. |
| « Aucun passage suffisamment pertinent dans le corpus validé. » | Aucun document ne semble traiter ce sujet. | Essayez d'autres mots. |
| « Saisissez une question. » ou « Saisissez un sujet de recherche. » | Le champ est vide. | Écrivez votre demande. |
