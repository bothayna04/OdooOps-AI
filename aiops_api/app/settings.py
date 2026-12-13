import os
from dataclasses import dataclass


def enabled(value: str) -> bool:
    return value.lower() in ('true', '1', 'yes', 'on')


@dataclass(frozen=True)
class Settings:
    sqlite_path: str = os.getenv('SQLITE_PATH', '/tmp/odooops-state.sqlite3')
    jobs_path: str = os.getenv('JOBS_PATH', '/tmp/odooops-jobs')
    logs_path: str = os.getenv('LOGS_PATH', '/tmp/odooops-logs')
    backups_path: str = os.getenv('BACKUPS_PATH', '/tmp/odooops-backups')
    webhook_token: str = os.getenv('WEBHOOK_TOKEN', '')
    admin_token: str = os.getenv('ADMIN_TOKEN', '')
    odoo_token: str = os.getenv('ODOOOPS_SHARED_TOKEN', '')
    odoo_endpoint: str = os.getenv('ODOO_ENDPOINT', 'http://odoo:8069/odooops/incidents')
    pg_host: str = os.getenv('POSTGRES_HOST', 'db')
    pg_user: str = os.getenv('POSTGRES_USER', 'odoo')
    pg_password: str = os.getenv('POSTGRES_PASSWORD', '')
    pg_database: str = os.getenv('ODOO_DB', 'odooops')
    enable_remediation: bool = enabled(os.getenv('ENABLE_REMEDIATION', 'false'))
    enable_ollama: bool = enabled(os.getenv('ENABLE_OLLAMA', 'false'))
    ollama_url: str = os.getenv('OLLAMA_URL', 'http://ollama:11434/api/generate')
    ollama_model: str = os.getenv('OLLAMA_MODEL', 'llama3.2:1b')
    cooldown_seconds: int = int(os.getenv('COOLDOWN_SECONDS', '600'))
    max_attempts: int = min(2, max(0, int(os.getenv('MAX_ATTEMPTS', '2'))))
    backup_interval_seconds: int = int(os.getenv('BACKUP_INTERVAL_SECONDS', '86400'))
    auto_backup: bool = enabled(os.getenv('AUTO_BACKUP', 'false'))
