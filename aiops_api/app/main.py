"""API locale + moteur AIOps; les droits Docker appartiennent uniquement au runner."""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
from pathlib import Path
import threading
from queue import Empty, Queue

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import requests

from .diagnosis import llm_diagnose, redact, rules
from .jobs import read_results, submit
from .settings import Settings
from .store import Store, utcnow

try:
    import psycopg
except ImportError:  # permet les tests unitaires hors Docker
    psycopg = None

log = logging.getLogger('odooops')
logging.basicConfig(level=logging.INFO)
config = Settings()
ai_results = Queue(maxsize=8)
ai_slot = threading.BoundedSemaphore(1)
store = Store(config.sqlite_path)
stop_event = threading.Event()


def authorized(received: str | None, expected: str) -> bool:
    return bool(received and expected and hmac.compare_digest(received, expected))


def require_admin(token):
    if not authorized(token, config.admin_token):
        raise HTTPException(401, 'Authentification administratrice requise')


def database_ok() -> bool:
    if psycopg is None:
        return False
    try:
        with psycopg.connect(host=config.pg_host, user=config.pg_user,
                             password=config.pg_password, dbname=config.pg_database,
                             connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute('SELECT 1')
                return cur.fetchone()[0] == 1
    except psycopg.Error:
        return False


def odoo_ok() -> bool:
    try:
        resp = requests.get('http://odoo:8069/web/login', timeout=4)
        return resp.status_code == 200
    except requests.RequestException:
        return False


def logfile() -> str:
    path = Path(config.logs_path) / 'odoo_tail.txt'
    try:
        return path.read_text(encoding='utf-8', errors='replace')[-10000:]
    except OSError:
        return ''


def alert_key(item: dict) -> str:
    labels = item.get('labels') or {}
    source = '\0'.join([str(labels.get('alertname', '')),
                         str(labels.get('instance', '')),
                         str(item.get('startsAt', ''))])
    return hashlib.sha256(source.encode('utf-8')).hexdigest()[:32]


def handle_alert(item: dict):
    labels = item.get('labels') or {}
    if labels.get('alertname') != 'OdooUnavailable':
        return None
    key = alert_key(item)
    incident = store.get_incident_by_key(key)
    if item.get('status') == 'resolved':
        if incident:
            store.update_incident(incident['id'], active=0, state='resolved',
                                  result='Sonde HTTP revenue a la normale')
        return incident
    if item.get('status') != 'firing':
        return None
    if incident is None:
        incident = store.add_alert(key, 'OdooUnavailable',
                                   str(labels.get('instance', 'odoo')),
                                   str(labels.get('severity', 'high')))
        log.info('Incident %s cree', incident['reference'])
    return incident


def try_schedule(incident: dict, diag: dict | None = None) -> bool:
    """Autorisation deterministe, jamais basee sur du texte produit par Ollama."""
    if not incident['active'] or not config.enable_remediation:
        return False
    if incident['state'] not in ('new', 'diagnosing'):
        return False
    if incident['attempts'] >= config.max_attempts:
        store.update_incident(incident['id'], state='manual', result='Limite atteinte')
        return False
    if incident['last_attempt_at']:
        elapsed = (datetime.now(timezone.utc) -
                   datetime.fromisoformat(incident['last_attempt_at'])).total_seconds()
        if elapsed < config.cooldown_seconds:
            return False
    diagnosis = diag or json.loads(incident['diagnosis'])
    if diagnosis.get('blocked_action'):
        store.update_incident(incident['id'], state='manual',
                              result='Action non autorisee suggeree par IA')
        return False
    if diagnosis.get('category') != 'odoo_unavailable':
        store.update_incident(incident['id'], state='manual',
                              result='Diagnostic incompatible avec auto-reparation')
        return False
    if not database_ok():
        store.update_incident(incident['id'], state='manual',
                              result='PostgreSQL non disponible: aucun restart')
        return False
    if odoo_ok():
        store.update_incident(incident['id'], state='resolved',
                              result='Odoo redevient accessible sans intervention')
        return False
    submit(store, config.jobs_path, 'restart_odoo', incident['id'])
    store.update_incident(incident['id'], attempts=incident['attempts'] + 1,
                          last_attempt_at=utcnow(), state='remediating',
                          action='restart_odoo.yml', result='Playbook en cours')
    return True

def start_ai_analysis(incident_id, base, safe_logs):
    """Lance une analyse IA sans bloquer le moteur AIOps."""
    if not config.enable_ollama:
        return

    if not ai_slot.acquire(blocking=False):
        log.info("Ollama occupe: diagnostic par regles conserve")
        return

    def worker():
        try:
            result = llm_diagnose(
                base,
                safe_logs,
                config.ollama_url,
                config.ollama_model
            )

            if result.source != "rules":
                ai_results.put_nowait(
                    (incident_id, result.model_dump())
                )
        except Exception:
            log.exception("Echec analyse Ollama")
        finally:
            ai_slot.release()

    threading.Thread(
        target=worker,
        daemon=True,
        name="odooops-ollama"
    ).start()


def apply_ai_results():
    """Enregistre les resultats IA depuis la boucle principale."""
    while True:
        try:
            incident_id, info = ai_results.get_nowait()
        except Empty:
            break

        try:
            incident = store.get_incident(incident_id)

            if incident:
                store.update_incident(
                    incident_id,
                    diagnosis=json.dumps(info, ensure_ascii=False)
                )
        finally:
            ai_results.task_done()
def process_incident(incident):
    if not incident['active']:
        return

    db_status = database_ok()
    safe_logs = redact(logfile())

    base = rules(
        safe_logs,
        db_healthy=db_status,
        unavailable=True
    )

    info = base.model_dump()

    store.update_incident(
        incident['id'],
        state='diagnosing',
        diagnosis=json.dumps(info, ensure_ascii=False)
    )

    # Les regles conservent le controle de la remediation.
    if not db_status:
        store.update_incident(
            incident['id'],
            state='manual',
            result='Intervention manuelle: base PostgreSQL indisponible'
        )

    elif not config.enable_remediation:
        store.update_incident(
            incident['id'],
            state='manual',
            result='Remediation automatique desactivee'
        )

    else:
        try_schedule(
            store.get_incident(incident['id']),
            info
        )

    # Analyse IA complementaire, sans attendre son resultat.
    start_ai_analysis(
        incident['id'],
        base,
        safe_logs
    )


def result_handler():
    for job, data in read_results(store, config.jobs_path):
        action = job['action']
        successful = bool(data['success'])
        output = redact(str(data.get('output', '')))[-900:]
        if action == 'restart_odoo' and job['incident_id']:
            incident = store.get_incident(job['incident_id'])
            if incident and incident['state'] != 'resolved':
                if successful and odoo_ok():
                    store.update_incident(incident['id'], state='resolved',
                                          result='Odoo fonctionnel apres Ansible')
                else:
                    terminal = incident['attempts'] >= config.max_attempts
                    store.update_incident(incident['id'],
                                          state='manual' if terminal else 'diagnosing',
                                          result='Echec playbook: ' + output)
        elif not successful and action in ('backup_odoo', 'verify_restore'):
            key = f'backup-error-{job["id"]}'
            inc = store.add_alert(key, action, 'local-backups', 'high')
            store.update_incident(inc['id'], state='manual', active=0,
                                  result='Echec sauvegarde/restore: ' + output)


def process_queued():
    for incident in store.list_incidents(150):
        if incident['state'] == 'new' and incident['active']:
            process_incident(incident)
        elif incident['state'] == 'diagnosing' and incident['active']:
            # Une seule nouvelle tentative apres le cooldown; 2 maximum.
            try_schedule(incident)


def sync_to_odoo():
    for inc in store.unsynced():
        try:
            response = requests.post(config.odoo_endpoint, json=Store.safe_payload(inc),
                                     headers={'X-OdooOps-Token': config.odoo_token}, timeout=4)
            if response.ok and response.json().get('ok') is True:
                # Ne pas effacer une mutation arrivee pendant la requete reseau.
                latest = store.get_incident(inc['id'])
                if latest['updated_at'] == inc['updated_at']:
                    store.update_incident(inc['id'], sync_pending=0)
            else:
                break
        except (requests.RequestException, ValueError):
            break


def schedule_backup():
    if not config.auto_backup or not database_ok():
        return
    last = store.last_backup_time()
    if last is None or (datetime.now(timezone.utc) - last).total_seconds() >= config.backup_interval_seconds:
        submit(store, config.jobs_path, 'backup_odoo')


def engine_loop():
    while not stop_event.is_set():
        try:
            result_handler()
            apply_ai_results()
            process_queued()
            sync_to_odoo()
            schedule_backup()
        except Exception:
            log.exception('Erreur du moteur, nouvelle tentative apres delai')
        stop_event.wait(5)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not all(len(secret) >= 20 for secret in
               (config.webhook_token, config.admin_token, config.odoo_token)):
        raise RuntimeError('Secrets manquants. Executer python scripts/bootstrap.py')
    stop_event.clear()
    thread = threading.Thread(target=engine_loop, daemon=True, name='aiops-worker')
    thread.start()
    yield
    stop_event.set()
    thread.join(timeout=6)


app = FastAPI(title='OdooOps AI', version='1.0.0', lifespan=lifespan,
              description='Supervision et remediation locale de demonstration')


class AlertBatch(BaseModel):
    status: str = 'firing'
    alerts: list[dict] = Field(default_factory=list, max_length=100)


class ManualLogs(BaseModel):
    logs: str = Field(min_length=1, max_length=10000)


@app.get('/')
def home():
    return FileResponse(Path(__file__).parent / 'static' / 'index.html')


@app.get('/api/health')
def health():
    return {'status': 'ok', 'time': utcnow(), 'remediation_enabled': config.enable_remediation,
            'ollama_enabled': config.enable_ollama}


@app.get('/api/overview')
def overview():
    result = {'incidents': store.stats(), 'postgres_ok': database_ok(),
              'odoo_ok': odoo_ok(), 'remediation_enabled': config.enable_remediation,
              'ollama_enabled': config.enable_ollama}
    try:
        response = requests.get('http://prometheus:9090/api/v1/query',
                                params={'query': 'probe_success{job="odoo_http"}'}, timeout=2)
        result['probe'] = response.json().get('data', {}).get('result', [])
    except (ValueError, requests.RequestException):
        result['probe'] = []
    return result


@app.get('/api/incidents')
def incidents():
    return store.list_incidents(100)


@app.get('/api/jobs')
def jobs():
    return store.list_jobs()


@app.get('/api/backups')
def backups():
    root = Path(config.backups_path)
    items = []
    if root.exists():
        for directory in sorted(root.iterdir(), reverse=True):
            manifest = directory / 'manifest.json'
            if directory.is_dir() and manifest.is_file():
                try:
                    items.append(json.loads(manifest.read_text(encoding='utf-8')))
                except (OSError, ValueError):
                    pass
    return items[:7]


@app.post('/api/alerts')
def alertmanager_hook(batch: AlertBatch, authorization: str | None = Header(None)):
    bearer = authorization[7:] if authorization and authorization.startswith('Bearer ') else None
    if not authorized(bearer, config.webhook_token):
        raise HTTPException(401, 'Webhook non autorise')
    accepted = 0
    for alert in batch.alerts:
        if handle_alert(alert) is not None:
            accepted += 1
    return {'received': len(batch.alerts), 'accepted': accepted}


@app.post('/api/diagnose')
def diagnose_manual(input_data: ManualLogs, x_odooops_admin: str | None = Header(None)):
    require_admin(x_odooops_admin)
    base = rules(input_data.logs, db_healthy=True, unavailable=False)
    safe = redact(input_data.logs)
    diagnosis = (llm_diagnose(base, safe, config.ollama_url, config.ollama_model)
                 if config.enable_ollama else base)
    return diagnosis.model_dump()


@app.post('/api/jobs/{action}')
def enqueue_manual(action: str, x_odooops_admin: str | None = Header(None)):
    require_admin(x_odooops_admin)
    if action not in ('backup_odoo', 'verify_restore'):
        raise HTTPException(400, 'Seuls backup_odoo et verify_restore sont disponibles ici')
    if not database_ok():
        raise HTTPException(409, 'PostgreSQL indisponible')
    if action == 'verify_restore' and not any(Path(config.backups_path).glob('*/manifest.json')):
        raise HTTPException(409, 'Aucune sauvegarde valide pour test de restauration')
    identifier = submit(store, config.jobs_path, action)
    return {'job_id': identifier, 'action': action, 'status': 'pending'}
