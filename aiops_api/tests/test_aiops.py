import json
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
import requests

from app import main
from app.diagnosis import llm_diagnose, redact, rules
from app.jobs import submit
from app.store import Store


@pytest.fixture(autouse=True)
def local_state(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'store', Store(str(tmp_path / 'incidents.sqlite3')))
    monkeypatch.setattr(main, 'config', replace(main.Settings(),
        jobs_path=str(tmp_path / 'jobs'), logs_path=str(tmp_path / 'logs'),
        enable_remediation=True))
    yield


def fake_alert(status='firing'):
    return {'status': status, 'startsAt': '2026-10-20T14:30:00Z',
            'labels': {'alertname': 'OdooUnavailable',
                       'instance': 'http://odoo:8069/web/login', 'severity': 'high'}}


def test_webhook_rejects_unauthorized():
    response = TestClient(main.app).post('/api/alerts', json={'alerts': [fake_alert()]})
    assert response.status_code == 401
    assert main.store.stats()['total'] == 0


def test_webhook_contract_and_deduplication():
    client = TestClient(main.app)
    payload = {'alerts': [fake_alert()]}
    headers = {'Authorization': 'Bearer ' + main.config.webhook_token}
    assert client.post('/api/alerts', json=payload, headers=headers).status_code == 200
    assert client.post('/api/alerts', json=payload, headers=headers).status_code == 200
    assert main.store.stats()['total'] == 1
    inc = main.store.list_incidents()[0]
    assert inc['reference'] == 'AIOPS-00001'
    payload = {'alerts': [fake_alert('resolved')]}
    assert client.post('/api/alerts', json=payload, headers=headers).status_code == 200
    assert main.store.list_incidents()[0]['state'] == 'resolved'


def test_database_down_never_restarts(monkeypatch):
    incident = main.store.add_alert('down-db', 'OdooUnavailable', 'odoo')
    main.store.update_incident(incident['id'], state='diagnosing',
                               diagnosis=json.dumps(rules('', True, True).model_dump()))
    monkeypatch.setattr(main, 'database_ok', lambda: False)
    assert main.try_schedule(main.store.get_incident(incident['id'])) is False
    assert main.store.get_incident(incident['id'])['state'] == 'manual'
    assert main.store.list_jobs() == []


def test_max_attempts_cannot_be_exceeded(monkeypatch):
    incident = main.store.add_alert('two-only', 'OdooUnavailable', 'odoo')
    main.store.update_incident(incident['id'], state='diagnosing', attempts=2,
                               diagnosis=json.dumps(rules('', True, True).model_dump()))
    monkeypatch.setattr(main, 'database_ok', lambda: True)
    assert main.try_schedule(main.store.get_incident(incident['id'])) is False
    assert main.store.get_incident(incident['id'])['state'] == 'manual'


def test_two_alerts_not_two_restart_jobs(monkeypatch):
    incident = main.store.add_alert('identical', 'OdooUnavailable', 'odoo')
    main.store.update_incident(incident['id'], state='diagnosing',
                               diagnosis=json.dumps(rules('', True, True).model_dump()))
    monkeypatch.setattr(main, 'database_ok', lambda: True)
    monkeypatch.setattr(main, 'odoo_ok', lambda: False)
    assert main.try_schedule(main.store.get_incident(incident['id'])) is True
    assert main.try_schedule(main.store.get_incident(incident['id'])) is False
    assert len(main.store.list_jobs()) == 1
    assert main.store.get_incident(incident['id'])['attempts'] == 1


def test_sensitive_data_redaction():
    log = 'password=xyz123 token:abcd Authorization: Bearer t123 user@demo.com 192.168.1.7'
    safe = redact(log)
    for value in ('xyz123', 'abcd', 't123', 'user@demo.com', '192.168.1.7'):
        assert value not in safe


def test_rules_fallback_classifies_python_exception():
    d = rules('Traceback (most recent call last):\nValueError: bad', db_healthy=True)
    assert d.category == 'python_exception'
    assert d.suggested_action == 'manual'


def test_unsafe_llm_action_blocked(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {'response': json.dumps({
                'category': 'odoo_unavailable', 'severity': 'high', 'summary': 'test',
                'evidence': 'test', 'confidence': 0.8,
                'suggested_action': 'restart_postgres'})}

    monkeypatch.setattr(requests, 'post', lambda *a, **k: Response())
    base = rules('', True, True)
    actual = llm_diagnose(base, 'untrusted', 'http://ollama/', 'small')
    assert actual.blocked_action is True
    assert actual.suggested_action == 'manual'


def test_llm_offline_fallback(monkeypatch):
    def fail(*a, **k):
        raise requests.Timeout('unavailable')

    monkeypatch.setattr(requests, 'post', fail)
    base = rules('timeout', True)
    assert llm_diagnose(base, 'timeout', 'http://fake/', 'test') == base


def test_job_whitelist_and_payload(tmp_path):
    with pytest.raises(ValueError):
        submit(main.store, str(tmp_path), 'restart_postgres')
    job_id = submit(main.store, str(tmp_path), 'backup_odoo')
    payload = json.loads((Path(tmp_path) / 'pending' / f'{job_id}.json').read_text())
    assert set(payload) == {'id', 'action'}
    assert payload['action'] == 'backup_odoo'


def test_odoo_offline_spool_then_sync(monkeypatch):
    inc = main.store.add_alert('spool-test', 'OdooUnavailable', 'odoo')

    def offline(*args, **kwargs):
        raise requests.ConnectionError('odoo offline')

    monkeypatch.setattr(requests, 'post', offline)
    main.sync_to_odoo()
    assert main.store.get_incident(inc['id'])['sync_pending'] == 1

    class OK:
        ok = True

        def json(self):
            return {'ok': True}

    monkeypatch.setattr(requests, 'post', lambda *args, **kwargs: OK())
    main.sync_to_odoo()
    assert main.store.get_incident(inc['id'])['sync_pending'] == 0


def test_admin_action_protection():
    response = TestClient(main.app).post('/api/jobs/backup_odoo')
    assert response.status_code == 401
    response = TestClient(main.app).post('/api/jobs/restart_odoo',
        headers={'X-OdooOps-Admin': main.config.admin_token})
    assert response.status_code == 400


def test_manual_log_api():
    response = TestClient(main.app).post('/api/diagnose', json={'logs': 'timeout expired'},
        headers={'X-OdooOps-Admin': main.config.admin_token})
    assert response.status_code == 200
    assert response.json()['category'] == 'timeout'
