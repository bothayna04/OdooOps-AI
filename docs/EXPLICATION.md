# Comprendre le projet — explication étape par étape

## Quel problème résout-il ?

Lorsqu'un ERP Odoo s'arrête, un opérateur devrait normalement regarder les logs, vérifier PostgreSQL, relancer le service, vérifier le rétablissement puis documenter l'incident. OdooOps AI automatise ce flux **seulement dans les circonstances sûres** et garde l'historique exploitable dans l'ERP.

## Exemple concret

La sonde HTTP n'obtient plus la page de connexion. Prometheus attend des échecs continus ; Alertmanager envoie un événement à FastAPI. Le moteur crée l'incident `AIOPS-00001`, vérifie que PostgreSQL fonctionne, consulte un diagnostic local et, si toutes les règles l'autorisent, demande à Ansible de redémarrer le conteneur `odooops_odoo`. Il vérifie le retour du site et passe l'incident à `resolved`. Odoo étant momentanément indisponible, l'incident a d'abord été enregistré dans SQLite : il est synchronisé lorsque l'ERP revient.

## Les technologies et leurs responsabilités

| Composant | Ce qu'il fait | Ce qu'il NE fait PAS |
|---|---|---|
| Odoo Community | ERP de démonstration et interface « Incidents » | N'exécute pas de commandes d'administration |
| PostgreSQL Docker | Stocke les données d'Odoo | N'est jamais redémarré automatiquement |
| Blackbox Exporter | Vérifie la réponse HTTP réelle | Ne répare pas les pannes |
| Prometheus | Echantillonne la sonde et déclenche la règle d'alerte | N'interprète pas les logs métier |
| Alertmanager | Regroupe, répète et résout les alertes | N'exécute pas les playbooks |
| FastAPI | Authentifie, déduplique, journalise, décide | N'a aucun accès au socket Docker |
| Ollama (facultatif) | Améliore le résumé des logs anonymisés | Ne produit aucune commande à exécuter |
| Ansible | Exécute des procédures fixes et vérifiables | Ne lance pas de commandes dictées par l'IA |
| SQLite | Sauvegarde les incidents quand Odoo est indisponible | N'est pas une alternative aux données ERP |
| GitHub Actions | Vérifie la qualité du code à chaque push | Ne déploie pas automatiquement chez toi |

## Pourquoi des règles avant l'IA ?

Un LLM peut halluciner ou obéir à du contenu malveillant présent dans les logs. Le LLM est donc **seulement consultatif**. L'action à effet réel est déterminée par `try_schedule()` : base disponible, diagnostic cohérent, Odoo inaccessible, action autorisée, cooldown respecté, maximum deux tentatives. La désactivation d'Ollama laisse fonctionner les règles et toute la chaîne de sécurité.

## Comment lire le tableau de bord ?

- « Disponibilité Odoo » : requête HTTP réelle sur le serveur.
- « PostgreSQL » : vérification SQL réelle.
- « Incidents » : enregistrements de SQLite (qui sont ensuite transmis à Odoo).
- « Jobs » : tâches Ansible déposées, puis résultats collectés.
- « Archives » : sauvegardes présentes dans `backups/` avec manifests.
- « Diagnostic » : tester un log fictif, sans modifier l'ERP.

## Personnalisation future (hors 14 jours)

Alertes courriel et Grafana ; rapports Power BI ; métriques de latence ; n8n pour tickets ; classification avancée d'incidents ; durcissement réseau ; AWX et stratégies de rollback ; CI avec tests Docker de bout en bout.
