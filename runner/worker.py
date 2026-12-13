"""Runner Ansible prive (SEUL composant ayant le socket Docker)."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

import docker

JOBS = Path(os.environ.get('JOBS_PATH', '/shared/jobs'))
LOGS = Path(os.environ.get('LOGS_PATH', '/shared/logs'))
ACTIONS = {
    'restart_odoo': '/workspace/ansible/playbooks/restart_odoo.yml',
    'backup_odoo': '/workspace/ansible/playbooks/backup_odoo.yml',
    'verify_restore': '/workspace/ansible/playbooks/verify_restore.yml',
}
UUID_FORMAT = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')


def refresh_odoo_logs():
    LOGS.mkdir(parents=True, exist_ok=True)
    try:
        client = docker.from_env()
        container = client.containers.get('odooops_odoo')
        if container.labels.get('com.docker.compose.project') != 'odooops-ai':
            return
        raw = container.logs(tail=80, timestamps=True)
        path = LOGS / 'odoo_tail.txt'
        temporary = path.with_suffix('.tmp')
        temporary.write_text(raw.decode('utf-8', errors='replace')[-10000:], encoding='utf-8')
        os.replace(temporary, path)
    except docker.errors.DockerException as exc:
        print('Logs indisponibles:', type(exc).__name__, flush=True)


def execute_job(path: Path):
    data = json.loads(path.read_text(encoding='utf-8'))
    job_id = data.get('id')
    action = data.get('action')
    if job_id != path.stem or not isinstance(job_id, str) or not UUID_FORMAT.fullmatch(job_id):
        raise ValueError('Identifiant de job invalide')
    if action not in ACTIONS or set(data) != {'id', 'action'}:
        raise ValueError('Action ou payload non autorise')
    command = ['ansible-playbook', '-i', '/workspace/ansible/inventory/local.yml', ACTIONS[action]]
    # Aucune interpolation de commandes provenant du webhook, des logs ou du LLM.
    proc = subprocess.run(command, cwd='/workspace', timeout=300, shell=False,
                          capture_output=True, text=True, check=False)
    return {'id': job_id, 'success': proc.returncode == 0,
            'output': (proc.stdout + '\n' + proc.stderr)[-2500:]}


def main():
    for folder in ('pending', 'processing', 'results'):
        (JOBS / folder).mkdir(parents=True, exist_ok=True)
    # Recuperation apres arret abrupt de runner: jobs idempotents sauf backup (horodatee).
    for path in (JOBS / 'processing').glob('*.json'):
        os.replace(path, JOBS / 'pending' / path.name)
    last_log_refresh = 0.0
    print('Runner Ansible pret; actions autorisees:', ', '.join(ACTIONS), flush=True)
    while True:
        if time.monotonic() - last_log_refresh > 10:
            refresh_odoo_logs()
            last_log_refresh = time.monotonic()
        for item in list((JOBS / 'pending').glob('*.json'))[:10]:
            processing = JOBS / 'processing' / item.name
            try:
                os.replace(item, processing)
                result = execute_job(processing)
            except (ValueError, json.JSONDecodeError, OSError, subprocess.TimeoutExpired) as exc:
                # Ne pas publier details sensibles d'environnement.
                result = {'id': processing.stem, 'success': False,
                          'output': 'Erreur runner: ' + type(exc).__name__}
            except Exception as exc:
                result = {'id': processing.stem, 'success': False,
                          'output': 'Echec runner: ' + type(exc).__name__}
            output = JOBS / 'results' / f'{processing.stem}.json'
            tmp = output.with_suffix('.tmp')
            tmp.write_text(json.dumps(result), encoding='utf-8')
            os.replace(tmp, output)
            processing.unlink(missing_ok=True)
            print('Job', result['id'], 'OK' if result['success'] else 'FAIL', flush=True)
        time.sleep(3)


if __name__ == '__main__':
    main()
