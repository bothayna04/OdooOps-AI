"""SQLite WAL: source locale fiable pour incidents, jobs et synchronisation Odoo."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript('''
                CREATE TABLE IF NOT EXISTS incidents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_key TEXT NOT NULL UNIQUE,
                    reference TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    alertname TEXT NOT NULL,
                    instance TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'high',
                    state TEXT NOT NULL DEFAULT 'new',
                    active INTEGER NOT NULL DEFAULT 1,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_attempt_at TEXT,
                    diagnosis TEXT NOT NULL DEFAULT '{}',
                    action TEXT NOT NULL DEFAULT '',
                    result TEXT NOT NULL DEFAULT '',
                    sync_pending INTEGER NOT NULL DEFAULT 1
                );
                CREATE INDEX IF NOT EXISTS idx_incident_state ON incidents(state);
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    incident_id INTEGER,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    completed_at TEXT,
                    result TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(incident_id) REFERENCES incidents(id)
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);
            ''')

    def connect(self):
        con = sqlite3.connect(self.path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('PRAGMA busy_timeout=15000')
        return con

    def add_alert(self, key: str, alertname: str, instance: str, severity: str = 'high'):
        now = utcnow()
        with self.connect() as con:
            con.execute('''INSERT OR IGNORE INTO incidents
                (incident_key,created_at,updated_at,alertname,instance,severity)
                VALUES(?,?,?,?,?,?)''', (key, now, now, alertname[:100], instance[:250], severity[:30]))
            row = con.execute('SELECT * FROM incidents WHERE incident_key=?', (key,)).fetchone()
            if not row['reference']:
                con.execute('UPDATE incidents SET reference=? WHERE id=?',
                            (f'AIOPS-{row["id"]:05d}', row['id']))
        return self.get_incident_by_key(key)

    def get_incident_by_key(self, key):
        with self.connect() as con:
            row = con.execute('SELECT * FROM incidents WHERE incident_key=?', (key,)).fetchone()
            return dict(row) if row else None

    def get_incident(self, incident_id):
        with self.connect() as con:
            row = con.execute('SELECT * FROM incidents WHERE id=?', (incident_id,)).fetchone()
            return dict(row) if row else None

    def update_incident(self, incident_id, **fields):
        valid = {'state', 'active', 'attempts', 'last_attempt_at', 'diagnosis',
                 'action', 'result', 'sync_pending', 'updated_at'}
        if not fields or not fields.keys() <= valid:
            raise ValueError('Champs incidents non autorises')
        fields.setdefault('updated_at', utcnow())
        fields.setdefault('sync_pending', 1)
        keys = list(fields)
        with self.connect() as con:
            con.execute('UPDATE incidents SET ' + ','.join(f'{k}=?' for k in keys)
                        + ' WHERE id=?', [fields[k] for k in keys] + [incident_id])

    def list_incidents(self, limit=100):
        with self.connect() as con:
            return [dict(row) for row in con.execute(
                'SELECT * FROM incidents ORDER BY id DESC LIMIT ?', (min(limit, 500),)).fetchall()]

    def unsynced(self, limit=20):
        with self.connect() as con:
            return [dict(row) for row in con.execute(
                'SELECT * FROM incidents WHERE sync_pending=1 ORDER BY id ASC LIMIT ?', (limit,))]

    def add_job(self, job_id, action, incident_id=None):
        with self.connect() as con:
            con.execute('INSERT INTO jobs (id,incident_id,action,created_at) VALUES(?,?,?,?)',
                        (job_id, incident_id, action, utcnow()))

    def complete_job(self, job_id, success, output):
        with self.connect() as con:
            row = con.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
            if not row or row['status'] != 'pending':
                return None
            con.execute('UPDATE jobs SET status=?,completed_at=?,result=? WHERE id=?',
                        ('success' if success else 'failed', utcnow(), str(output)[:1500], job_id))
            return dict(row)

    def list_jobs(self, limit=40):
        with self.connect() as con:
            return [dict(row) for row in con.execute(
                'SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?', (limit,))]

    def last_backup_time(self):
        with self.connect() as con:
            row = con.execute('''SELECT created_at FROM jobs
                WHERE action='backup_odoo' ORDER BY created_at DESC LIMIT 1''').fetchone()
        return datetime.fromisoformat(row['created_at']) if row else None

    def stats(self):
        with self.connect() as con:
            rows = con.execute('SELECT state,COUNT(*) AS n FROM incidents GROUP BY state')
            states = {row['state']: row['n'] for row in rows}
            total = con.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]
            pending = con.execute('SELECT COUNT(*) FROM incidents WHERE sync_pending=1').fetchone()[0]
            return {'total': total, 'states': states, 'waiting_odoo_sync': pending}

    @staticmethod
    def safe_payload(row):
        try:
            diag = json.loads(row['diagnosis'])
        except (ValueError, TypeError):
            diag = {}
        return {
            'incident_key': row['incident_key'],
            'reference': row['reference'],
            'created_at': row['created_at'],
            'state': row['state'],
            'alertname': row['alertname'],
            'instance': row['instance'],
            'severity': row['severity'],
            'attempts': row['attempts'],
            'diagnosis': json.dumps(diag, ensure_ascii=False)[:4000],
            'action': row['action'][:100],
            'result': row['result'][:1000],
        }
