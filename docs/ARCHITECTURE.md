# Architecture technique — OdooOps AI

```mermaid
flowchart TD
    U[Administratrice / Tableau de bord local 8088]
    O[Odoo Community 20 + addon Incidents / 8070]
    DB[(PostgreSQL: DB odooops)]
    B[Blackbox Exporter /probe]
    P[Prometheus / 15 s]
    A[Alertmanager / Bearer]
    F[FastAPI / contrôles, déduplication, SQLite]
    L[Ollama optionnel / JSON explicatif]
    Q[(Queue jobs JSON atomiques)]
    R[Runner privé Ansible + Docker socket]
    X[Restart Odoo / max 2 / cooldown]
    K[(Backups DB+Filestore / max 7)]
    O --> B --> P --> A --> F
    DB --> O
    U --> F
    F -. Logs expurgés .-> L
    F --> Q --> R
    R --> X --> O
    R --> K
    F -->|Contrôleur HTTP authentifié, sync différée| O
    F -->|SQL SELECT 1 avant toute correction| DB
```

## WF-01 · Détection / remédiation

1. Blackbox Exporter sonde `http://odoo:8069/web/login` toutes les 15 secondes (via Prometheus).
2. Prometheus génère `OdooUnavailable` après 45 secondes d'échec continu.
3. Alertmanager envoie un POST interne authentifié à FastAPI.
4. FastAPI calcule une clé de déduplication stable : `sha256(alertname + instance + startsAt)`, sauvegarde dans SQLite puis produit un diagnostic.
5. Avant remédiation, **SELECT 1 PostgreSQL**, HTTP Odoo, compteur d'essais et intervalle de refroidissement sont vérifiés.
6. FastAPI dépose un job JSON avec action fixe `restart_odoo`.
7. Runner isolé exécute **uniquement** `ansible/playbooks/restart_odoo.yml`.
8. Le playbook redémarre **le seul conteneur `odooops_odoo`** puis valide la page HTTP.
9. SQLite conserve l'historique ; le moteur synchronise vers Odoo au retour de son API.

## WF-02 · Diagnostic des incidents

Les dernières lignes de logs sont collectées depuis Docker par le runner ; FastAPI les **anonymise** et applique des règles (connexion PostgreSQL, traceback, timeout, HTTP down). Le résultat facultatif d'Ollama est validé par Pydantic. La sortie est un JSON `category / severity / summary / evidence / confidence / suggested_action`.

**Frontière de sécurité :** le LLM ne peut pas donner un ordre arbitraire, autoriser un redémarrage PostgreSQL ni modifier le workflow. L'analyse déterministe conserve la décision finale et refuse explicitement une sortie contenant une action inconnue.

## WF-03 · Sauvegarde / restauration

Le runner Ansible appelle un utilitaire Python utilisant Docker SDK :

- `pg_dump -Fc` sur la base de démonstration `odooops`.
- Récupération de l'archive de `/var/lib/odoo/filestore/odooops`.
- Manifeste horodaté avec tailles et SHA-256 ; rétention des 7 dernières archives complètes.
- Copie du dump dans PostgreSQL, création d'une **base temporaire distincte**, `pg_restore`, `SELECT count(*) FROM pg_tables`, suppression de la base de test.
- Vérification de lisibilité et de chemins de l'archive filestore ; aucun écrasement des données actives.

## WF-04 · Historique Odoo

L'addon `odoo_aiops_incident` déclare `odoo.aiops.incident`, un rôle `Operator`, une vue liste/formulaire et un contrôleur privé `/odooops/incidents` utilisant le jeton `ODOOOPS_SHARED_TOKEN` transmis via en-tête. En cas d'arrêt de l'ERP, l'incident demeure en **SQLite avec `sync_pending=1`** jusqu'à acceptation du serveur Odoo.

## WF-05 · CI

Push GitHub → installation des dépendances → Ruff → pytest (15 cas présents dans le code) → YAML → Ansible syntax et lint → Docker build FastAPI. Pas de déploiement automatique en production.

## Ports

| Hôte local | Conteneur | Port interne |
|---|---|---|
| 127.0.0.1:8070 | odoo | 8069 |
| 127.0.0.1:8088 | aiops | 8000 |
| 127.0.0.1:9095 | prometheus | 9090 |
| 127.0.0.1:9096 | alertmanager | 9093 |
| Aucun | db | 5432, réseau Docker uniquement |

## Mise en garde

Le montage `docker.sock` confère des droits quasi administrateur sur l'hôte. Le runner est privé, mais ce choix **n'est pas sécurisé comme un produit de production** : utiliser uniquement des données et une instance Odoo fictives.
