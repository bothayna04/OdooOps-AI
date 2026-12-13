import os
from pathlib import Path

# Obligatoire avant import du module app.main / collecte pytest.
os.environ['WEBHOOK_TOKEN'] = 'webhook_token_test_not_a_real_secret'
os.environ['ADMIN_TOKEN'] = 'admin_token_test_not_a_real_secret'
os.environ['ODOOOPS_SHARED_TOKEN'] = 'odoo_token_test_not_a_real_secret'
os.environ['SQLITE_PATH'] = str(Path('/tmp') / 'odooops-test-state.sqlite3')
os.environ['AUTO_BACKUP'] = 'false'
os.environ['ENABLE_REMEDIATION'] = 'true'
