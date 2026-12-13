# OdooOps AI — supervision et auto-réparation d'un ERP Odoo

**Prototype AIOps local** conforme au cahier des charges du 19 octobre 2026 : **Odoo Community 20**, PostgreSQL, **Blackbox Exporter → Prometheus → Alertmanager**, **FastAPI**, Ansible, diagnostic déterministe avec **Ollama facultatif**, sauvegarde/restauration de test, addon Odoo pour les incidents et GitHub Actions.

> **Bilan historique rapporté dans le README d’origine (Windows / Docker Desktop, non revérifié lors de la publication).** Les sept services Docker ont ete demarres et verifies. La surveillance Prometheus, les alertes Alertmanager, la detection et la reparation automatique d'une panne Odoo par Ansible ont ete validees. Trois incidents resolus sont visibles dans Odoo. Les sauvegardes fonctionnent et un test isole a restaure 137 tables PostgreSQL, avec verification de 59 elements du filestore. Les 13 tests automatises Python passent, Ruff ne signale aucune erreur et la syntaxe de 9 fichiers YAML a ete verifiee. Ollama reste facultatif et non valide. La restauration complete d'une instance Odoo avec son filestore n'a pas ete testee. Ce prototype n'est PAS destine a la production.

## 1. Prérequis

- Windows 10/11 avec **Docker Desktop + WSL2**, Docker Compose v2, 6 à 8 Go de RAM disponibles (davantage avec Ollama).
- Python 3.12+ sur Windows (uniquement pour générer le `.env`, pas besoin d'installer les dépendances FastAPI sur Windows).
- Connexion internet **au premier lancement** pour télécharger les images Docker et les paquets du runner. Le fonctionnement ultérieur est local.
- Garder l'installation Odoo Windows préexistante **inchangée** sur `localhost:8069`. Le prototype se connecte exclusivement à sa base PostgreSQL Docker, jamais à la base Windows existante.

## 2. Installation PowerShell (depuis le dossier extrait)

```powershell
# Vérifications
py --version
docker --version
docker compose version

# 1. Paramètres secrets locaux (génération UNE FOIS)
py scripts/bootstrap.py

# 2. Lancer UNIQUEMENT PostgreSQL de démonstration
docker compose up -d db

# 3. Initialiser UNE FOIS la base OdooOps et le module incidents
#    À NE PAS refaire après que la base existe.
docker compose run --rm odoo -d odooops -i base,odoo_aiops_incident --stop-after-init --without-demo

# 4. Démarrer tous les services locaux (hors Ollama optionnel)
docker compose up -d --build

# 5. Contrôler les conteneurs et les logs
docker compose ps
docker compose logs --tail=60 aiops runner odoo

# 6. Vérifier les endpoints (PowerShell)
Invoke-RestMethod http://127.0.0.1:8088/api/health
Invoke-RestMethod http://127.0.0.1:8088/api/overview
```

**Si la base `odooops` existe déjà**, ne rejouez pas l'initialisation `-i` : exécutez simplement `docker compose up -d --build`. Les données sont conservées dans les volumes Docker dédiés.

### Adresses locales

| Interface | URL | Rôle |
|---|---|---|
| **Console OdooOps AI** | http://127.0.0.1:8088 | Dashboard incidents, diagnostics et sauvegardes |
| **ERP Odoo de démonstration** | http://127.0.0.1:8070/web | Application et menu « OdooOps AI → Incidents » |
| Prometheus | http://127.0.0.1:9095 | Requête `probe_success` / alertes |
| Alertmanager | http://127.0.0.1:9096 | Groupes d'alertes |
| API FastAPI | http://127.0.0.1:8088/docs | Documentation interactive, endpoints admin protégés |

Tous les ports publiés sur l'hôte sont limités à `127.0.0.1`. **Le PostgreSQL Docker n'ouvre aucun port 5432 sur Windows.**

## 3. Démonstration de 3 scénarios

### Scénario A : arrêt d'Odoo et réparation automatique

```powershell
docker stop odooops_odoo
```

Blackbox mesure HTTP toutes les 15 secondes. La règle Prometheus exige une défaillance maintenue pendant 45 secondes ; le délai réel jusqu'à l'alerte inclut le cycle d'évaluation et Alertmanager. Sous conditions (PostgreSQL opérationnel, état d'alerte cohérent, limite de tentatives, cooldown), FastAPI crée un job `restart_odoo`. Le **runner privé** lance `ansible/playbooks/restart_odoo.yml`. Le service redevient accessible sur `8070` et l'incident doit passer à `resolved`.

Consultez `http://127.0.0.1:8088`, puis **Odoo → OdooOps AI → Incidents**. Si aucun module n'est visible, vérifiez l'initialisation et les droits utilisateur.

### Scénario B : PostgreSQL inaccessible — aucun restart DB

```powershell
docker stop odooops_db
docker stop odooops_odoo
# Après la détection, vérifiez que l'incident indique manual / database_unreachable.
# Aucun playbook de redémarrage PostgreSQL n'existe.
# Pour rétablir manuellement la démonstration :
docker start odooops_db
docker start odooops_odoo
```

Attention : lorsque PostgreSQL est inaccessible, Odoo peut parfois servir une page HTTP de façon partielle : arrêtez aussi le conteneur Odoo pour forcer une vraie panne HTTP et produire l'alerte.

### Scénario C : sauvegarde et restauration contrôlée

1. Ouvrir la console `http://127.0.0.1:8088`.
2. Récupérer `ADMIN_TOKEN` dans `.env` (NE PAS le publier).
3. Cliquer **Sauvegarder** ; attendre un statut `success` dans « Exécutions Ansible ».
4. Cliquer **Tester restauration** : un `pg_restore` a lieu dans une **base PostgreSQL distincte temporaire**.
5. Consulter `backups/backup-*/manifest.json` et `restore-test.json`. Le contrôle vérifie les tables restaurées, les SHA-256 et la lisibilité de l'archive filestore.

**Attention :** le test vérifie le contenu de l'archive filestore, mais ne démarre pas une deuxième instance Odoo avec ces fichiers ; une restauration ERP complète avec filestore est un test supplémentaire utile avant toute utilisation réelle.

## 4. Activer le diagnostic IA local (Ollama)

Le projet démarre en **mode règles seules** pour fonctionner sur une machine modeste. Pour activer le LLM :

```powershell
docker compose --profile ai up -d ollama
docker exec odooops_ollama ollama pull llama3.2:1b
notepad .env
# Modifier ENABLE_OLLAMA=false en ENABLE_OLLAMA=true.
# Pour utiliser le conteneur optionnel, ajouter OLLAMA_URL=http://ollama:11434/api/generate.
# Enregistrer.
docker compose up -d --force-recreate aiops
```

Dans le panneau « Diagnostic intelligent », coller par exemple :

```text
Traceback (most recent call last):
  File "odoo/http.py", line 23
ValueError: invalid record
```

Ollama propose un JSON **strictement validé**. Si le modèle est indisponible ou propose une action non autorisée, le moteur refuse l'action ou retombe sur les règles. Il ne transforme **jamais** les instructions du LLM en commande shell.

## 5. Structure

```text
odooops-ai/
├── compose.yaml                      # Conteneurs, volumes, réseaux isolés
├── .env.example, scripts/bootstrap.py
├── aiops_api/app/                   # API, règles, dashboard, SQLite, queue
├── aiops_api/tests/                 # 15 cas de test présents dans le code
├── addons/odoo_aiops_incident/      # Modèle, ACL, vues, contrôleur HTTP
├── runner/                          # Worker Ansible ayant le socket Docker
├── ansible/playbooks/               # Restart, backup, restore-test
├── monitoring/                       # Blackbox, Prometheus, Alertmanager
├── .github/workflows/ci.yml         # Ruff, pytest, YAML, Ansible, Docker
├── docs/                             # Architecture, tutoriel, scénarios
├── runtime/                          # Etat/queue (non versionné)
└── backups/                          # Dumps, filestore, preuves (non versionnés)
```

## 6. Vérification des tests Python (sans Docker)

Dans WSL2/Linux ou un environnement Python :

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r aiops_api/requirements-dev.txt
PYTHONPATH=aiops_api pytest -q aiops_api/tests
ruff check aiops_api/app aiops_api/tests runner scripts
```

Dans PowerShell Windows :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r aiops_api\requirements-dev.txt
$env:PYTHONPATH='aiops_api'
.\.venv\Scripts\python.exe -m pytest -q aiops_api\tests
```

L'Ansible runner lui-même s'exécute **dans un conteneur Linux**, jamais directement dans PowerShell.

## 7. Sécurité & limites

- L'API AIOps ne voit pas le socket Docker ; seul le runner dispose de cet accès très privilégié.
- Le runner ne connaît que trois playbooks à chemins fixes, sans paramètres d'exécution contrôlés par l'IA.
- Le redémarrage automatique est limité à **deux essais** et un **cooldown 600 secondes**, paramétrables à la baisse en cas de démonstration.
- Avant redémarrage : vérification de PostgreSQL par vraie requête SQL ; **pas de redémarrage PostgreSQL automatique**.
- Secrets générés localement, `.env`, `secrets`, `runtime`, `backups` exclus de Git.
- Webhook Alertmanager Bearer authentifié ; module Odoo contrôlé par token ; endpoints admin protégés ; ports sur loopback.
- Alertes dédupliquées ; SQLite persiste en cas d'arrêt Odoo, puis resynchronise.
- Durées de sauvegarde et restauration adaptées à une **base fictive locale**, pas à des volumes de production.
- **Grafana, e-mail, AWX, Kubernetes, cloud et notification n8n** sont P1/évolutions : non implémentés dans cette version.
- **Reproduire la démonstration sur un poste local dédié** avec `SCENARIOS_DE_DEMO.md`. Les anciennes captures et sauvegardes privées ne sont pas distribuées.

## 8. Arrêt et nettoyage

```powershell
docker compose down
# Les données restent dans les volumes : la commande ci-dessous les EFFACE,
# y compris la base de démonstration. Elle n'efface pas votre Odoo Windows.
# docker compose down -v
```

Ne lancez **pas** `docker compose down -v` sauf si vous acceptez la suppression totale des volumes de ce projet.

Voir [Architecture](ARCHITECTURE.md), [explication pédagogique](EXPLICATION.md), [démo](SCENARIOS_DE_DEMO.md) et [bilan de tests](TESTS_ET_LIMITES.md).

