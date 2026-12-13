"""Verifie les URL locales sans bibliotheques externes."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

URLS = [
    ('AIOps', 'http://127.0.0.1:8088/api/health'),
    ('Odoo', 'http://127.0.0.1:8070/web/login'),
    ('Prometheus', 'http://127.0.0.1:9095/-/healthy'),
    ('Alertmanager', 'http://127.0.0.1:9096/-/healthy'),
]

if __name__ == '__main__':
    for name, url in URLS:
        try:
            with urlopen(url, timeout=6) as response:
                body = response.read(500).decode('utf-8', errors='replace')
                if name == 'AIOps':
                    body = json.loads(body)['status']
                print(f'[OK] {name}: {response.status} {body[:40]}')
        except (OSError, ValueError, HTTPError, URLError) as exc:
            print(f'[ERREUR] {name}: {type(exc).__name__}')
