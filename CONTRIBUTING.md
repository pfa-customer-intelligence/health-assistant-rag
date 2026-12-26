# Contribuer

- Choisir une tâche prête et s'assigner soi-même à l'issue : un responsable unique par tâche. Renseigner le responsable et fixer l'estimation avec le groupe avant démarrage.
- Conserver de préférence une seule tâche principale en cours. Chaque membre choisit quatre tâches au total ; équilibrer la charge réelle.
- Créer une branche par tâche, `tXX-description` (exemple : `t01-documents-mesure`).
- Ouvrir une PR liée à l'issue par `Closes #N`. Le responsable du dépôt (@AdnaneEDr) valide toutes les PR avant fusion sur `main`, une fois les contrôles automatiques réussis ([CI/CD](docs/t22.md)).
- Une livraison = code/configuration + résultat exploitable + vérifications + courte procédure de reproduction (sources, versions, hypothèses et limites). Les tests et la documentation accompagnent chaque réalisation.
- Une tâche refusée revient à son responsable pour correction. Une tâche bloquée indique sa cause ; une autre tâche indépendante peut être prise.
- Utiliser les états À faire, Prête, En cours, À valider, Bloquée, Terminée. Une tâche dépendante commence lorsque ses entrées sont disponibles et validées ; toute la phase est validée avant la suivante.
- Au début de chaque phase, convenir des formats et interfaces : identifiants, catégories, pages, dates, champs API et erreurs. Les opérations internes restent une checklist de la tâche.
- Aucun secret ni fichier de données de travail dans Git : secrets dans `.env` ignoré. Les documents de cadrage dans `docs/` sont les sources du projet.
- Chaque suivi précise résultat obtenu, prochaine action et blocages. Ne présumer aucun calendrier ; dates et estimations sont fixées par le groupe.

Usage informatif, pas de diagnostic ni de prescription. Respecter le périmètre et les critères des deux documents sources.
