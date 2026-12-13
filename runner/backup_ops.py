"""Sauvegarde et restauration TEST sur DB distincte; jamais sur la DB active."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
from datetime import datetime, timezone
from uuid import uuid4

import docker

ROOT = Path(os.getenv('BACKUPS_PATH', '/backups'))
DB_NAME = os.getenv('ODOO_DB', 'odooops')
DB_USER = os.getenv('POSTGRES_USER', 'odoo')
DB_CONTAINER = os.getenv('POSTGRES_CONTAINER', 'odooops_db')
ODOO_CONTAINER = os.getenv('ODOO_CONTAINER', 'odooops_odoo')


def safe_containers():
    client = docker.from_env()
    db = client.containers.get(DB_CONTAINER)
    odoo = client.containers.get(ODOO_CONTAINER)
    for ctr in (db, odoo):
        if ctr.labels.get('com.docker.compose.project') != 'odooops-ai':
            raise RuntimeError('Conteneur hors projet OdooOps AI')
    return db, odoo


def exec_checked(container, command):
    result = container.exec_run(command)
    if result.exit_code != 0:
        raise RuntimeError('Commande de sauvegarde/restauration refusee (exit != 0)')
    return result.output


def sha256(path: Path):
    value = hashlib.sha256()
    with path.open('rb') as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def backup():
    db, odoo = safe_containers()
    ROOT.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    dest = ROOT / f'backup-{stamp}-{uuid4().hex[:6]}'
    dest.mkdir(mode=0o700)
    try:
        dump = exec_checked(db, ['pg_dump', '-Fc', '-U', DB_USER, '-d', DB_NAME])
        if len(dump) < 100 or not dump.startswith(b'PGDMP'):
            raise RuntimeError('Dump PostgreSQL invalide')
        dbfile = dest / 'database.dump'
        dbfile.write_bytes(dump)
        stream, _ = odoo.get_archive(f'/var/lib/odoo/filestore/{DB_NAME}')
        filestore = dest / 'filestore.tar'
        with filestore.open('wb') as fp:
            for chunk in stream:
                fp.write(chunk)
        with tarfile.open(filestore, 'r') as archive:
            members = archive.getmembers()
            if not members:
                raise RuntimeError('Filestore vide/illisible')
        manifest = {
            'backup_id': dest.name,
            'created_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'database': DB_NAME,
            'database_bytes': dbfile.stat().st_size,
            'filestore_bytes': filestore.stat().st_size,
            'database_sha256': sha256(dbfile),
            'filestore_sha256': sha256(filestore),
            'verification': 'dump et archive non vides (restauration a tester)',
        }
        (dest / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        # Garder sept sauvegardes completes. Ne jamais supprimer un autre repertoire.
        old = sorted(item for item in ROOT.glob('backup-*')
                     if item.is_dir() and (item / 'manifest.json').exists())
        for folder in old[:-7]:
            shutil.rmtree(folder)
        print(json.dumps({'ok': True, 'backup_id': dest.name, 'bytes':
                          manifest['database_bytes'] + manifest['filestore_bytes']}))
    except Exception:
        shutil.rmtree(dest, ignore_errors=True)
        raise


def put_dump(container, path: Path, destname: str):
    tarcontent = io.BytesIO()
    with tarfile.open(fileobj=tarcontent, mode='w') as archive:
        info = tarfile.TarInfo(destname)
        info.size = path.stat().st_size
        info.mode = 0o600
        with path.open('rb') as fp:
            archive.addfile(info, fp)
    tarcontent.seek(0)
    if not container.put_archive('/tmp', tarcontent.getvalue()):
        raise RuntimeError('Impossible de copier le dump dans PostgreSQL')


def restore_test():
    db, _odoo = safe_containers()
    candidates = sorted(path for path in ROOT.glob('backup-*')
                        if (path / 'manifest.json').exists())
    if not candidates:
        raise RuntimeError('Pas de sauvegarde disponible')
    source = candidates[-1]
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8'))
    dump, filestore = source / 'database.dump', source / 'filestore.tar'
    if sha256(dump) != manifest['database_sha256'] or sha256(filestore) != manifest['filestore_sha256']:
        raise RuntimeError('Integrite des archives non respectee')
    with tarfile.open(filestore, 'r') as archive:
        members = archive.getmembers()
        if not members or any(m.issym() or m.islnk() or m.isdev() for m in members):
            raise RuntimeError('Archive filestore potentiellement dangereuse')
        # Controle d'extraction dans un environnement virtuel: chemins relatifs uniquement.
        if any(m.name.startswith('/') or '..' in Path(m.name).parts for m in members):
            raise RuntimeError('Chemin archive hors sandbox')
    restore_db = 'odooops_restore_' + uuid4().hex[:10]
    filename = restore_db + '.dump'
    put_dump(db, dump, filename)
    restore_details = None
    try:
        exec_checked(db, ['createdb', '-U', DB_USER, restore_db])
        exec_checked(db, ['pg_restore', '--exit-on-error', '--no-owner', '--no-acl',
                          '-U', DB_USER, '-d', restore_db, f'/tmp/{filename}'])
        count = exec_checked(db, ['psql', '-U', DB_USER, '-d', restore_db, '-Atc',
                                  "SELECT count(*) FROM pg_tables WHERE schemaname='public';"])
        tables = int(count.decode('utf-8').strip())
        if tables < 1:
            raise RuntimeError('Restauration sans tables metier')
        restore_details = {'ok': True, 'backup_id': source.name,
                           'tables_restored': tables, 'filestore_members': len(members),
                           'restored_into_separate_database': restore_db}
    finally:
        # NE JAMAIS toucher la base ERP originale.
        removed = db.exec_run(['dropdb', '--if-exists', '-U', DB_USER, restore_db])
        db.exec_run(['rm', '-f', f'/tmp/{filename}'])
    if removed.exit_code != 0:
        raise RuntimeError('Impossible de supprimer la base temporaire de test')
    if restore_details is None:
        raise RuntimeError('Echec restauration de test')
    restore_details['isolated_test_database_removed'] = True
    report = source / 'restore-test.json'
    report.write_text(json.dumps(restore_details, indent=2), encoding='utf-8')
    print(json.dumps(restore_details))



if __name__ == '__main__':
    if len(sys.argv) != 2 or sys.argv[1] not in ('backup', 'restore-test'):
        raise SystemExit('Usage: python -m runner.backup_ops backup|restore-test')
    if sys.argv[1] == 'backup':
        backup()
    else:
        restore_test()
