# Rapport qualité du lot T03

Contrôle documentaire du 7 décembre 2026. Quatre PDF originaux, dix pages avec des sections retenues et 109 positions de page dans les exports. Les quatre documents sont en `draft` dans le catalogue.

| Référence | Pages physiques du PDF | Contenu contrôlé |
| --- | --- | --- |
| `DOC_T03_01` | 9, 25–27 et 33–34 | Portée du guide, classes de médicaments de première intention (§ 3.4) et fréquence du suivi (§ 3.7). Les blocs de recommandation, le public visé, la force des recommandations, le niveau de preuve et leurs limites restent consultables. La phrase qui se poursuit de la page 26 à la page 27 conserve ses deux repères. |
| `DOC_T03_02` | 17 et 26 | Texte d’éducation sur la maladie rénale et fiche récapitulative sur la prévention des complications. Les pages imprimées portent les numéros 14 et 23. Les schémas, les fiches d’urgence et les pourcentages de réduction des risques présents ailleurs dans le manuel sont hors de la sélection. |
| `DOC_T03_03` | 1 | Bloc « Faire le bilan » de la fiche destinée aux médecins en France. Les éléments du bilan ont été remis dans l’ordre visuel de lecture, avec les titres d’origine. |
| `DOC_T03_04` | 1 | Résumé complet d’une étude de cohorte britannique sur les complications cardiovasculaires. La méthode, les résultats, leur interprétation et la notice de licence restent ensemble. La page imprimée porte le numéro 1899. |

## Vérifications

- Les quatre fichiers correspondent aux empreintes et aux nombres de pages du catalogue. Les numéros cités renvoient à l’ordre physique du PDF, couverture comprise. Le mode `--check` reproduit la vérification du contenu à l’octet.
- Les zones de texte des pages retenues ont été comparées à leur mise en page. Les en-têtes hors sujet, pieds de page et étiquettes de schémas ont été écartés. Les ajustements portent sur les espaces et les ligatures. La sélection conserve le texte source.
- L’édition française de l’OMS est datée de 2022. L’indication « janv 2020 » du manuel marocain vient du nom du PDF. Le manuel crédite le Bureau régional de l’OMS pour le Pacifique occidental pour la version initiale et le ministère marocain pour son adaptation. Le champ date de la fiche de l’Assurance Maladie est vide. La date du *Lancet* est celle du numéro imprimé.
- Le rapport mondial OMS 2025 est déjà référencé sous `DOC_T02_01`. Il peut être cité pour plusieurs thèmes avec cette référence commune. Le contrôle avec le catalogue T01 reste à faire à sa publication. [Catalogue T02 proposé](https://github.com/pfa-customer-intelligence/health-assistant-rag/pull/26/files)

## Validation à consigner avant indexation

- Le référent vérifie quels passages conviennent à un assistant grand public au Maroc, en particulier l’applicabilité du bilan publié pour les médecins français et l’actualité du manuel marocain. La page 9 précise la population du guide de l’OMS. Conserve les délais et les valeurs dans leur contexte. Les chiffres du *Lancet* décrivent des associations observées dans une cohorte britannique d’adultes, sans maladie cardiovasculaire au début du suivi. Ils documentent les complications et restent rattachés à l’étude et à sa population.
- © Organisation mondiale de la Santé, 2022, ISBN 978-92-4-006146-0. L’extraction reprend la licence de l’édition française. [Édition française de l’OMS](https://www.who.int/fr/publications/b/59565) · [CC BY-NC-SA 3.0 IGO](https://creativecommons.org/licenses/by-nc-sa/3.0/igo/deed.fr)
- © Rapsomaniki et al., *The Lancet*, 2014, DOI `10.1016/S0140-6736(14)60685-1`. La version publiée indique une licence CC BY en page 1. [Version publiée sur UCL Discovery](https://discovery.ucl.ac.uk/id/eprint/1431745/)
- La licence de réutilisation du manuel marocain reste à confirmer. Pour la fiche de l’Assurance Maladie, la réutilisation au-delà de la consultation individuelle est soumise aux conditions d’autorisation écrite du site. L’équipe doit consigner ces décisions avant toute diffusion ou intégration des extraits concernés. [Conditions d’utilisation d’ameli.fr](https://www.ameli.fr/assure/mentions-legales-cgu)
- Pour élargir le contenu grand public après comparaison avec T01 et T02, l’OMS propose une fiche en français sur les complications et l’Assurance Maladie une page sur le suivi, dont une section sur les consultations. L’intégration de ces pages Web dépend du format de citation que l’équipe retiendra pour les documents sans pagination. [Fiche OMS](https://www.who.int/fr/news-room/fact-sheets/detail/hypertension) · [Suivi médical sur ameli.fr](https://www.ameli.fr/assure/sante/themes/hypertension-arterielle-hta/suivi-medical-hygiene-vie)
