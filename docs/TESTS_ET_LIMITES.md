# Bilan historique des tests et de la recette

> Ce document conserve les résultats de la première génération du prototype. Le code publié contient 15 cas de test (dont deux tests asynchrones supplémentaires) ; leurs résultats doivent être revérifiés. Le README d’origine rapporte ensuite une validation locale sur Windows, non reproduite lors de la publication.

## Tests automatisés effectivement exécutés pendant la génération

Environnement Python 3.13.5, sans moteur Docker :

- **13 tests pytest : 13 réussites.** Incluent authentification webhook, déduplication, traitement resolved, protection lorsque la DB est indisponible, limite 2 essais, refus d'actions non autorisées, expurgation de données sensibles, fallback Ollama, queue Odoo hors ligne, endpoints admin.
- **Compilation Python : validée** (`compileall`).
- **Validation syntaxique YAML : validée** (9 fichiers YAML/YML).
- **Vues XML Odoo : bien formées** (validation XML, pas installation réelle).
- **Ruff, ansible-lint, Docker build, démarrage Odoo 20, tests end-to-end : non exécutés ici**. Le runner Docker n'est pas disponible dans cet environnement et l'installation de Ruff n'a pas été possible hors ligne.

## Matrice d'acceptation (cahier des charges)

| ID | Vérification | Statut livré |
|---|---|---|
| T01 | HTTP DOWN → alerte → restart contrôlé → santé | Implémenté, validation Docker sur PC nécessaire |
| T02 | PostgreSQL DOWN → aucun redémarrage DB | Test unitaire de politique OK ; intégration sur PC nécessaire |
| T03 | Timeout / exception Python → diagnostic structuré | Test unitaire OK |
| T04 | Sauvegarde puis restauration base séparée | Code + playbook livrés ; test Docker sur PC nécessaire |
| T05 | Odoo DOWN → file SQLite → synchronisation | Test unitaire avec simulation réseau OK |
| T06 | Webhook doublé → un incident et une action | Test unitaire OK |
| T07 | Suggestion LLM interdite → intervention manuelle | Test unitaire OK |
| T08 | Push → lint + tests + build GitHub Actions | Workflow livré ; push réel et statut CI à confirmer |

## Limites à garder à l'esprit

Ce livrable est un **prototype complet en code**, pas une stack démontrée sur l'hôte : Docker, modèles IA et base de données ne peuvent pas être exécutés dans l'environnement de préparation. Il n'y a donc pas de fausses captures d'écran, de vidéo produite ni de rapport affirmant la réussite des tests end-to-end.

La restauration PostgreSQL est réellement isolée dans une nouvelle base temporaire, mais le filestore n'est **pas** réimporté sur une seconde instance Odoo (contrôle de l'archive uniquement). Les limitations du montage Docker socket et les garanties réduites de sécurité empêchent tout usage en production.
