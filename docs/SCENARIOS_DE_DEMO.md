# Démonstration à enregistrer (4 à 6 minutes)

**Avant l'enregistrement :** lancer la stack selon le README ; vérifier les URL 8070 et 8088, ouvrir Prometheus et Odoo. Vérifier l'espace disque libre (dumps DB + filestore). Ces scénarios sont destinés aux conteneurs **odooops_***, pas à ton installation ERP Windows.

### Séquence 1 — Présentation (40 s)

Afficher le tableau de bord OdooOps AI : les services Odoo/PostgreSQL doivent être verts. Montrer le menu `OdooOps AI → Incidents` dans Odoo.

### Séquence 2 — Autoguérison Odoo (1 min 30)

PowerShell : `docker stop odooops_odoo`. Montrer `probe_success` dans Prometheus, l'alerte OdooUnavailable, puis les états new → diagnosing → remediating → resolved sur le tableau de bord. Vérifier `docker compose ps` et `http://127.0.0.1:8070/web/login` après correction. Montrer l'entrée synchronisée dans l'addon Odoo.

**À connaître :** les règles d'alerte doivent attendre plusieurs sondes ratées ; le temps varie avec les cycles de Prometheus et Alertmanager. Si Docker redémarre automatiquement Odoo avant que l'alerte ne se déclenche, revoir le scénario d'arrêt manuel et `docker compose logs`.

### Séquence 3 — Diagnostic IA (45 s)

Dans « Diagnostic intelligent », entrer : `Traceback (most recent call last): ValueError invalid record`. Montrer `category=python_exception` et `suggested_action=manual`. Si Ollama est activé, expliquer la structure JSON et la validation Pydantic.

### Séquence 4 — Sauvegarde + restauration (1 min)

Utiliser la clé admin stockée dans le `.env` local (ne jamais la filmer). Cliquer Sauvegarder puis Tester restauration, attendre les résultats des jobs et montrer le manifeste SHA-256, ainsi que `restore-test.json` et `tables_restored`.

### Séquence 5 — Sécurité + conclusion (50 s)

Montrer les trois playbooks autorisés, le cooldown, l'interdiction de redémarrer PostgreSQL, et la file SQLite persistante. Finir par le pipeline GitHub Actions vert **si le push a été réellement testé**.

## Captures à réaliser sur Windows

1. `01_dashboard_services.png`
2. `02_odoo_incident.png`
3. `03_prometheus_probe.png`
4. `04_job_restart.png`
5. `05_backup_restore.png`
6. `06_github_ci.png`

Ne pas partager de `.env`, jetons, logs bruts contenant des identifiants, ni d'informations de clients.
