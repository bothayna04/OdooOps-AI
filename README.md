<p align="center"><img src="assets/banner.svg" alt="OdooOps AI — ERP Observability and Intelligent Automation" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-FastAPI-BCA7DF?style=flat-square" alt="Python and FastAPI">
  <img src="https://img.shields.io/badge/Odoo-ERP-DDA7C8?style=flat-square" alt="Odoo">
  <img src="https://img.shields.io/badge/Docker-Compose-AADDD0?style=flat-square" alt="Docker">
  <img src="https://img.shields.io/badge/Ansible-Automation-E8B8CA?style=flat-square" alt="Ansible">
  <img src="https://img.shields.io/badge/Prometheus-Observability-CBB6E8?style=flat-square" alt="Prometheus">
  <img src="https://img.shields.io/badge/Ollama-Optional%20LLM-BADFD3?style=flat-square" alt="Ollama">
</p>

## Overview

OdooOps AI is an academic engineering prototype for **AIOps, ERP monitoring and controlled self-healing**, developed in the context of the ISIC engineering program at ENSA El Jadida. It combines observability, incident management, infrastructure automation and optional local generative AI to improve the resilience of a demonstration Odoo ERP.

## Key features

| Capability | Implementation |
| :--- | :--- |
| Observability | HTTP availability probes with Blackbox Exporter, Prometheus rules and Alertmanager webhooks |
| Incident management | Authenticated FastAPI endpoints, SQLite persistence, alert deduplication, live dashboard and Odoo incident addon |
| Controlled remediation | Ansible restart workflow with PostgreSQL health checks, cooldown and a maximum of two attempts |
| Intelligent diagnosis | Deterministic rules, optional asynchronous Ollama analysis, structured validation and fallback |
| Backup & recovery testing | PostgreSQL dumps, filestore archives, SHA-256 manifests and restoration into an isolated temporary database |
| CI | GitHub Actions workflow for lint, Python tests, YAML, Ansible and API image build |

## Architecture

```mermaid
flowchart LR
    O[Odoo ERP] --> B[Blackbox Exporter]
    B --> P[Prometheus]
    P --> A[Alertmanager]
    A --> F[FastAPI AIOps]
    F --> S[(SQLite incidents)]
    F -. optional diagnosis .-> L[Ollama]
    F --> Q[Job queue]
    Q --> R[Ansible runner]
    R --> O
    R --> D[(PostgreSQL)]
    R --> K[Backup archives]
    F --> I[Odoo incident addon]
    F --> U[Operations dashboard]
```

The rule engine, not the LLM, controls remediation. Only allowlisted tasks are executed. If PostgreSQL is unavailable, the system requires manual intervention rather than automatically restarting the database.

## Technical stack

- **Backend & data:** Python, FastAPI, Pydantic, SQLite, PostgreSQL
- **ERP:** Odoo Community 20, custom Odoo module, XML views and access controls
- **DevOps & observability:** Docker Compose, Ansible, Prometheus, Blackbox Exporter, Alertmanager, GitHub Actions
- **AI:** Ollama, Llama 3.2, rule-based diagnosis, asynchronous analysis
- **Frontend:** HTML, CSS, JavaScript

## Repository structure

```text
addons/odoo_aiops_incident/  # ERP incident tracking module
aiops_api/                  # API, dashboard, persistence and 15 test cases
ansible/                    # Restart, backup and restore verification playbooks
monitoring/                 # Prometheus, Alertmanager and Blackbox configs
runner/                     # Restricted job dispatcher and backup utilities
scripts/                    # Local initialization and health checks
docs/                       # Architecture, installation and validation notes
assets/                     # Portfolio banner
.github/workflows/          # CI pipeline
compose.yaml                # Local demonstration stack
.env.example                # Placeholder configuration, no real secrets
```

## Getting started

Use a **dedicated local demonstration environment**, not an existing production ERP. Docker Desktop / Compose and Python 3.12+ are required. The bootstrap script generates local credentials and directories.

```bash
python scripts/bootstrap.py
docker compose up -d db
docker compose run --rm odoo -d odooops -i base,odoo_aiops_incident --stop-after-init --without-demo
docker compose up -d --build
```

Initialize the Odoo database only once. The [French installation guide](docs/INSTALLATION_FR.md) explains prerequisites, Windows commands, optional Ollama configuration and demonstration scenarios.

| Local service | URL |
| :--- | :--- |
| Operations dashboard | http://127.0.0.1:8088 |
| Odoo ERP | http://127.0.0.1:8070 |
| API documentation | http://127.0.0.1:8088/docs |
| Prometheus | http://127.0.0.1:9095 |
| Alertmanager | http://127.0.0.1:9096 |

## Validation & limitations

The code includes 15 test cases, including two for asynchronous AI behavior. The original project documentation reports local Docker validation and isolated PostgreSQL restoration; those results have not been independently reproduced for this publication. Full Odoo restoration with a reattached filestore and the optional LLM integration require further validation.

**Local prototype only:** the runner mounts the Docker socket, granting significant host privileges. Never expose this stack or use it against real ERP data without a production security redesign. No deployment pipeline is included.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Technical explanation](docs/EXPLICATION.md)
- [Installation guide (French)](docs/INSTALLATION_FR.md)
- [Demo scenarios](docs/SCENARIOS_DE_DEMO.md)
- [Historical test results and limitations](docs/TESTS_ET_LIMITES.md)

---

<p align="center">Academic engineering portfolio · <a href="https://github.com/bothayna04">Bothayna Akhdar-Idrissi</a> · ENSA El Jadida</p>
