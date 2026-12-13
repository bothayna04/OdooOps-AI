"""Transfert atomique d'ordres fixes vers runner prive; pas de commandes arbitraires."""
import json
import os
import uuid
from pathlib import Path

ALLOWED_ACTIONS = frozenset({'restart_odoo', 'backup_odoo', 'verify_restore'})


def submit(store, base_path: str, action: str, incident_id=None) -> str:
    if action not in ALLOWED_ACTIONS:
        raise ValueError('Playbook non autorise')
    folder = Path(base_path) / 'pending'
    folder.mkdir(parents=True, exist_ok=True)
    identifier = str(uuid.uuid4())
    job = {'id': identifier, 'action': action}  # aucun parametre executable
    store.add_job(identifier, action, incident_id)
    temporary = folder / f'{identifier}.tmp'
    temporary.write_text(json.dumps(job), encoding='utf-8')
    os.replace(temporary, folder / f'{identifier}.json')
    return identifier


def read_results(store, base_path: str):
    folder = Path(base_path) / 'results'
    folder.mkdir(parents=True, exist_ok=True)
    completed = []
    for path in list(folder.glob('*.json'))[:20]:
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            job = store.complete_job(data['id'], bool(data['success']), data.get('output', ''))
            if job:
                completed.append((job, data))
            path.unlink()
        except (KeyError, ValueError, OSError):
            continue
    return completed
