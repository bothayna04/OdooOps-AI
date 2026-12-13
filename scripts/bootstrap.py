"""Prepare la configuration locale sans versionner les secrets."""
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]
env = ROOT / '.env'
keys = ('POSTGRES_PASSWORD', 'ODOOOPS_SHARED_TOKEN', 'WEBHOOK_TOKEN', 'ADMIN_TOKEN')
if env.exists():
    content = env.read_text(encoding='utf-8')
    data = dict(line.strip().split('=', 1) for line in content.splitlines()
                if line and not line.startswith('#') and '=' in line)
    if any(data.get(key, '').startswith('REPLACE') or not data.get(key) for key in keys):
        raise SystemExit('Le fichier .env existe, mais les secrets sont invalides. Editez-le sans supprimer vos donnees.')
    print('Fichier .env existant conserve.')
else:
    content = (ROOT / '.env.example').read_text(encoding='utf-8')
    for key in keys:
        content = content.replace(f'{key}=REPLACE_WITH_GENERATED_VALUE', f'{key}={secrets.token_hex(24)}')
    env.write_text(content, encoding='utf-8')
    print('.env cree avec des secrets aleatoires.')

data = dict(line.strip().split('=', 1) for line in env.read_text(encoding='utf-8').splitlines()
            if line and not line.startswith('#') and '=' in line)
secret_file = ROOT / 'secrets' / 'alertmanager_token'
secret_file.parent.mkdir(exist_ok=True)
secret_file.write_text(data['WEBHOOK_TOKEN'] + '\n', encoding='utf-8')
try:
    # Le conteneur Alertmanager lit en utilisateur non privilegie.
    # Token monte en lecture seule, fichier exclu de Git.
    secret_file.chmod(0o644)
    env.chmod(0o600)
except OSError:
    pass
for name in ['runtime/jobs/pending', 'runtime/jobs/processing', 'runtime/jobs/results', 'runtime/data', 'runtime/logs', 'backups']:
    (ROOT / name).mkdir(parents=True, exist_ok=True)
print('Configuration terminee. Les tokens sont dans .env (ne pas publier).')
