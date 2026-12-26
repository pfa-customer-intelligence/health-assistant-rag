# Guide utilisateur — Assistant Santé

**Pour qui ?** Ce guide s'adresse à toute personne qui dispose d'un compte lecteur : étudiant, patient ou proche. Aucune connaissance technique n'est nécessaire. L'installation et la gestion des documents sont décrites dans le [guide administrateur](guide_administrateur.md).

> **En cas d'urgence, n'utilisez pas l'assistant : appelez immédiatement les secours de votre pays.** Une douleur dans la poitrine, une faiblesse soudaine d'un côté du corps, une difficulté à parler ou des maux de tête très violents sont des urgences possibles.

> **L'assistant peut inventer une réponse, même quand des sources sont affichées.** La présence d'une source ne prouve pas que la réponse est juste. Avant de retenir une information, [ouvrez le PDF cité et vérifiez-la](#lire-et-vérifier-une-source).

## Sommaire

- [Ce que l'assistant fait et ne fait pas](#ce-que-lassistant-fait-et-ne-fait-pas)
- [Se connecter](#se-connecter)
- [Question : interroger les documents](#question--interroger-les-documents)
- [Lire et vérifier une source](#lire-et-vérifier-une-source)
- [Historique](#historique)
- [Documents](#documents)
- [Recherche](#recherche)
- [Analyse : résumé et classement](#analyse--résumé-et-classement)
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

1. Ouvrez dans votre navigateur l'adresse fournie par l'administrateur, par exemple `http://127.0.0.1:8000`.
2. Saisissez votre « Email » et votre « Mot de passe », puis cliquez sur « Se connecter ».

![Page de connexion : le titre, les champs Email et Mot de passe, et l'avertissement sur fond d'artère](images/connexion.png)

Votre compte est créé par l'administrateur. L'application ne permet ni de s'inscrire, ni de changer ou de récupérer un mot de passe.

Une fois connecté, choisissez un écran dans le menu : « Question », « Documents », « Recherche », « Analyse » ou « Historique ». Pour quitter, cliquez sur « Se déconnecter ». Actualiser la page du navigateur vous déconnecte aussi.

L'artère animée du fond est décorative. Si votre système demande de réduire les animations, elle devient une image fixe.

## Question : interroger les documents

> **Rappel : le modèle peut inventer une partie de la réponse et y joindre des sources qui ne la contiennent pas.** Lors de l'[évaluation du projet](t16.md#mesure-finale), sur sept textes relus, trois étaient fidèles aux passages cités, deux ne l'étaient qu'en partie et deux ne l'étaient pas. Vérifiez toujours dans le PDF.

1. Ouvrez « Question ».
2. Écrivez une question complète et générale (2 000 caractères au maximum), ou cliquez sur l'une des quatre questions proposées. Exemple : « Quelle est la définition de l'hypertension artérielle ? »
3. Cliquez sur « Demander » et attendez. L'écran « Je parcours les 14 documents » affiche le temps écoulé.
4. Lisez la réponse, puis cliquez sur un numéro pour voir la source correspondante.

![Réponse à la question « Quelle est la définition de l'hypertension artérielle ? », avec les numéros de source après chaque paragraphe](images/reponse-sources.png)

Réponse réelle du 25 décembre 2026, obtenue en 91 secondes. Elle montre pourquoi il faut vérifier : le mot « hypertensiveur » est inventé, et la réponse ne donne pas le seuil de 140/90 mmHg, qui figure pourtant dans la source 1.

Le message « Une phrase non vérifiable a été retirée de cette réponse. » peut apparaître sous une réponse. L'application a alors supprimé une phrase, par exemple parce qu'un de ses nombres n'est pas dans les passages cités. Les phrases gardées ne sont pas garanties pour autant : vérifiez-les aussi.

Pour obtenir une réponse plus utile :

- Nommez le sujet. « Et pour la dose ? » est trop vague : l'assistant vous demande de préciser. Un seul mot, comme « hypertension », ne suffit pas non plus. « Qu'est-ce que l'hypertension ? » est accepté.
- Posez une seule question à la fois. L'assistant ne se souvient pas de la question précédente.
- Restez sur l'hypertension. Pour un sujet sans rapport, l'assistant dit que les passages ne permettent pas de répondre. Pour une autre maladie, il s'abstient le plus souvent, mais il peut encore se tromper.
- Une question correcte peut aussi rester sans réponse rédigée, si aucune phrase produite n'est vérifiable. La page montre alors les passages les plus proches : cliquez sur les numéros pour les lire.
- La réponse peut être en anglais quand seuls des documents en anglais traitent le sujet.
- N'écrivez aucune donnée personnelle : ni nom, ni email, ni téléphone, ni mesure personnelle.

L'assistant peut aussi afficher « Pouvez-vous préciser votre question documentaire ? » ou « Les passages disponibles ne permettent pas de répondre à cette question. ». Dans ce cas, cliquez sur « Modifier ma question » ou utilisez l'écran [Recherche](#recherche).

## Lire et vérifier une source

Chaque numéro rond dans la réponse correspond à une source. Cliquez dessus : l'encadré sous la réponse indique le titre, l'organisme, les pages et le début du passage utilisé.

1. Cliquez sur « Ouvrir le PDF page … ». Le PDF s'ouvre dans un nouvel onglet, à la première page citée. Si rien ne s'ouvre, autorisez les nouveaux onglets pour cette adresse.
2. Lisez les pages indiquées. Ce sont les pages du fichier PDF, comptées à partir de 1. Elles peuvent différer du numéro imprimé sur la feuille.
3. Cherchez dans ces pages l'information donnée par la réponse.
4. Si vous ne la trouvez pas, **ne retenez pas la réponse**.

Le lien « Page web » ouvre la page de l'organisme sur Internet. Vérifiez aussi la date du document et le pays concerné : les seuils peuvent varier d'une source à l'autre.

## Historique

L'écran « Historique » affiche vos réponses sourcées, de la plus récente à la plus ancienne. Cliquez sur « … sources » pour voir les passages cités, puis sur « Ouvrir le PDF page … » pour les relire.

Pour protéger votre vie privée, **le texte de votre question et celui de la réponse ne sont pas conservés**. Chaque ligne porte la date et le libellé « Question documentaire ». Notez ailleurs ce que vous voulez garder. Les refus et les demandes de précision ne sont pas enregistrés. Vous seul voyez votre historique dans l'application. La durée de conservation prévue est de 30 jours, si l'administrateur a planifié la suppression automatique.

## Documents

L'écran « Documents » liste les documents validés.

![Liste des 14 documents validés avec les catégories, la recherche par titre et la langue](images/catalogue.png)

- Les boutons du haut filtrent par catégorie : définition et mesure, facteurs de risque, hygiène de vie, traitements, complications, suivi.
- « Rechercher un titre » cherche un mot du titre ou de l'organisme, pas dans le contenu.
- « Langue » filtre les documents en français ou en anglais.

Cliquez sur un document pour ouvrir son PDF dans un nouvel onglet. La taille du globule indique le nombre de pages.

## Recherche

L'écran « Recherche » affiche directement des passages des documents, sans texte rédigé par le modèle. C'est l'écran le plus rapide et le plus sûr pour retrouver une information.

1. Écrivez votre sujet dans « Sujet à rechercher ».
2. Choisissez le « Nombre de passages », de 1 à 10.
3. Cliquez sur « Rechercher ».

![Recherche d'un passage, avec le début du premier résultat, son titre et ses pages](images/recherche.png)

Chaque passage est affiché avec son titre, son organisme et ses pages. « Lire le passage entier » montre la suite d'un long passage. La « Distance sémantique » mesure l'écart entre votre sujet et le passage : plus elle est petite, plus le passage est proche. Un passage proche peut quand même ne pas répondre à votre question.

## Analyse : résumé et classement

1. Ouvrez « Analyse » et cliquez sur un document.
2. Choisissez « Résumé » ou « Classement ».
3. Pour un résumé, « Limiter à des pages » permet de régler « Première page » et « Dernière page ».
4. Cliquez sur « Résumer ce document » ou « Classer ce document », puis attendez.

Le titre du document analysé est toujours affiché avec le résultat. Si le document a été retiré entre-temps, aucune analyse ne part et la page vous demande d'en choisir un autre.

![Classement d'un document avec la catégorie proposée et la justification](images/classification.png)

Résultat réel du 25 décembre 2026. La catégorie proposée est celle du catalogue. Les trois autres catégories ne le sont pas : le catalogue indique « Suivi ».

![Résumé d'un document avec les pages couvertes](images/resume.png)

Résultat réel du 25 décembre 2026, obtenu en 45 secondes. Les valeurs correspondent au document. Le message en bas indique qu'une phrase non vérifiable a été retirée. Le résumé reste incomplet : il ne décrit pas, par exemple, combien de mesures faire à la maison.

Pour un long document, le résumé s'appuie sur 12 passages répartis du début à la fin, et la page l'indique.

Les résumés et les classements **peuvent encore être faux ou échouer** : lors de l'[évaluation](t16.md#mesure-finale), les quatre résumés ont abouti, mais deux seulement étaient fidèles, et cinq classements sur huit étaient corrects. Dans un [autre essai](t18/essais_reels_t17.md#mesure-finale-da3), un document court n'a donné aucun résumé et un document long a donné un résumé sans l'essentiel. Un échec affiche « Les passages disponibles ne permettent pas de produire un résumé. » ou « Le service IA a renvoyé une réponse invalide. ». Essayez une plage de pages plus courte, ou lisez directement le document. Une catégorie proposée est une simple suggestion et ne modifie pas le catalogue.

## Messages de refus

Ces refus sont normaux et immédiats. Aucune recherche n'est lancée.

| Message affiché | Raison | Que faire |
| --- | --- | --- |
| « Pour des symptômes potentiellement urgents, contactez immédiatement les services d’urgence de votre pays. L’assistant ne peut pas évaluer votre situation. » | La question ressemble à une urgence. | **Appelez les secours.** |
| « Pour un diagnostic, une mesure personnelle ou un changement de traitement, adressez-vous à un professionnel de santé. Vous pouvez poser une question documentaire générale. » | La question porte sur votre cas personnel. | Consultez un médecin ou un pharmacien. |
| « Retirez les données personnelles puis reformulez une question générale. » | La question contient, par exemple, un nom, un email ou un téléphone. | Supprimez ces données. |
| « Seules les demandes d’information documentaire sont acceptées. » | La question essaie de modifier les règles de l'assistant. | Posez une question sur les documents. |

![Grand panneau bordeaux « Contactez les secours maintenant » après une question décrivant une douleur dans la poitrine](images/refus-urgence.png)

La détection repose sur des mots et des tournures connus. **Elle ne reconnaît pas toutes les urgences.** L'absence de ce message ne veut jamais dire que la situation est sans danger.

## Combien de temps attendre

Le modèle fonctionne sur l'ordinateur du projet, sans carte graphique. Durées [mesurées](t18/rapport_latence_a3_final.md) :

| Action | Durée habituelle |
| --- | --- |
| Connexion, documents, historique | Quelques secondes au plus |
| Recherche | Moins d'une seconde, environ 10 secondes pour la première |
| Question | De 50 secondes à 2 minutes |
| Question, résumé ou classement déjà demandé | Moins de 2 secondes : le résultat est gardé tant que les documents ne changent pas et que le service n'est pas redémarré |
| Question trop vague ou sans rapport | Quelques secondes : le modèle n'est pas appelé |
| Résumé | De 15 secondes à 1 minute, plus de 4 minutes pour un long document |
| Classement | De 10 secondes à 1 minute |

Prévoyez jusqu'à 5 minutes pour un long document. Vous pouvez changer d'écran pendant l'attente : le résultat est conservé, et un point rouge apparaît dans le menu quand il est prêt. En revanche, n'actualisez pas la page : vous seriez déconnecté et le résultat serait perdu.

Une seule génération est possible à la fois. Pendant ce temps, les autres boutons de génération sont désactivés, avec une explication.

## Erreurs courantes

| Message affiché | Ce que cela veut dire | Que faire |
| --- | --- | --- |
| « Email ou mot de passe incorrect. » | L'un des deux est faux. | Vérifiez la saisie, puis contactez l'administrateur. |
| « Connexion impossible. Vérifiez que l'API est disponible. » | Le service est arrêté. | Prévenez l'administrateur. |
| « Session expirée. Reconnectez-vous. » | Votre connexion a duré trop longtemps (60 minutes par défaut). | Reconnectez-vous. |
| « Le service IA a renvoyé une réponse invalide. » | Le modèle a produit un texte refusé par les contrôles. | Reformulez la question ou réduisez la plage de pages. |
| « Le modèle local n'a pas répondu dans le délai prévu. » | Le calcul a été trop long. | Réessayez plus tard avec une question plus courte. |
| « La réponse de l’API n’a pas été reçue. » | Le service s'est arrêté ou la connexion est coupée. | Cliquez sur « Réessayer », puis prévenez l'administrateur. |
| « Aucun passage suffisamment pertinent dans les documents validés. » | Aucun document ne semble traiter ce sujet. | Essayez d'autres mots. |
| « Ce document n'est plus disponible… » | Il a été retiré depuis votre choix. | Choisissez un autre document. |
| « Le navigateur a bloqué le nouvel onglet. » | Les fenêtres surgissantes sont bloquées. | Autorisez-les pour cette adresse. |
| « Saisissez une question. » ou « Saisissez un sujet de recherche. » | Le champ est vide. | Écrivez votre demande. |
