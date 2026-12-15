"""Restore the bundled original AdventureWorks schemas and data in one transaction."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import zipfile

from psycopg import sql

from data_pipeline import managed_database, quote
from query_runner import ROOT, SCHEMAS, database_backend

BASELINE = ROOT / 'assets/reset'
ALIASES = ('pe','hr','pr','pu','sa')
DOMAINS = ('OrderNumber','AccountNumber','Flag','NameStyle','Name','Phone')


def baseline_status(backend, baseline=None):
    """Validate the reset archive before any live database is changed."""
    if backend not in ('postgres','sqlite'):
        raise ValueError('Backend must be postgres or sqlite.')
    baseline=Path(baseline or BASELINE)
    try:
        manifest=json.loads((baseline/'manifest.json').read_text())
        archive=baseline/f'original-{backend}.zip'
        expected=manifest['archives'][archive.name]
        with archive.open('rb') as stream:
            digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if digest!=expected:
            raise ValueError('Original-data archive checksum failed. Rebuild or restore assets/reset before resetting.')
        with zipfile.ZipFile(archive) as bundle:
            if bundle.testzip() is not None:
                raise ValueError('The original-data archive is damaged.')
            if backend=='sqlite':
                for schema in SCHEMAS:
                    if f'{schema}.sqlite3' not in bundle.namelist():
                        raise ValueError('The original SQLite snapshot is incomplete.')
            else:
                installer=bundle.read('install.sql').decode('utf-8')
                for _,name,_ in _copy_parts(installer)[1]:
                    if name not in bundle.namelist():
                        raise ValueError('The original PostgreSQL import is incomplete.')
                bundle.getinfo('verify.sql')
    except (OSError,KeyError,json.JSONDecodeError,zipfile.BadZipFile) as error:
        raise ValueError('Original AdventureWorks reset assets are unavailable. Restore assets/reset or run scripts/build_reset_assets.py locally.') from error
    return manifest


def _copy_parts(installer):
    """Split only psql COPY directives; SQL blocks/DO bodies stay intact for PostgreSQL."""
    chunks=[]
    copies=[]
    current=[]
    pattern=re.compile(r"^\\copy ([\w.]+) FROM '(?:\./)?([^']+)' (.*?);\s*$")
    for line in installer.splitlines(keepends=True):
        if line.startswith(('\\pset ', '\\dt ')):
            continue
        if line.startswith('\\'):
            match=pattern.match(line)
            if not match:
                raise ValueError('Unsupported command in original PostgreSQL installer.')
            chunks.append(''.join(current));current=[]
            copies.append(match.groups())
        else:
            current.append(line)
    chunks.append(''.join(current))
    return chunks,copies


def _restore_postgres(db, bundle):
    db.execute('SET LOCAL search_path=public')
    for schema in ('star',*ALIASES,*SCHEMAS):
        db.connection.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
    for domain in DOMAINS:
        db.connection.execute(sql.SQL('DROP DOMAIN IF EXISTS public.{} CASCADE').format(sql.Identifier(domain)))
    installer=bundle.read('install.sql').decode('utf-8').replace(
        'CREATE EXTENSION tablefunc;', 'CREATE EXTENSION IF NOT EXISTS tablefunc;')
    installer=installer.replace("FROM information_schema.columns WHERE column_default LIKE 'nextval(%'",
        "FROM information_schema.columns WHERE column_default LIKE 'nextval(%' AND table_schema IN "
        "('person','humanresources','production','purchasing','sales','dbo')")
    chunks,copies=_copy_parts(installer)
    for index,chunk in enumerate(chunks):
        if chunk.strip():
            db.connection.execute(chunk,prepare=False)
        if index<len(copies):
            table,name,options=copies[index]
            # Names/options come only from the checksummed original installer, never user input.
            with db.connection.cursor() as cursor:
                with cursor.copy(f'COPY {table} FROM STDIN {options}') as copy:
                    with bundle.open(name) as source:
                        while block:=source.read(1024*1024):
                            copy.write(block)
    db.connection.execute(bundle.read('verify.sql').decode('utf-8'),prepare=False)


def _drop_sqlite_objects(db, schema):
    objects=db.rows(f'''SELECT type,name FROM {quote(schema)}.sqlite_master
        WHERE name NOT LIKE 'sqlite_%' AND type IN ('view','table') ORDER BY type DESC''')
    for obj in objects:
        db.execute(f'DROP {obj["type"].upper()} IF EXISTS {quote(schema)}.{quote(obj["name"])}')


def _restore_sqlite(db, bundle):
    with tempfile.TemporaryDirectory(prefix='aw-original-') as temp:
        for schema in SCHEMAS:
            path=Path(temp)/f'{schema}.sqlite3'
            with bundle.open(f'{schema}.sqlite3') as source, path.open('wb') as target:
                while block:=source.read(1024*1024):
                    target.write(block)
            _drop_sqlite_objects(db,schema)
            with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as original:
                objects=original.execute("SELECT type,name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END").fetchall()
                for kind,name,definition in objects:
                    if kind!='table':
                        continue
                    ddl=re.sub(r'^CREATE TABLE ',f'CREATE TABLE {quote(schema)}.',definition,count=1,flags=re.I)
                    db.execute(ddl)
                    rows=original.execute(f'SELECT * FROM {quote(name)}')
                    placeholders=','.join('?' for _ in rows.description)
                    while batch:=rows.fetchmany(5000):
                        db.connection.executemany(f'INSERT INTO {quote(schema)}.{quote(name)} VALUES ({placeholders})',batch)
                for kind,name,definition in objects:
                    if kind=='table':
                        continue
                    ddl=re.sub(r'^(CREATE (?:UNIQUE )?(?:INDEX|VIEW|TRIGGER)) ',
                               lambda m:m[1]+f' {quote(schema)}.',definition,count=1,flags=re.I)
                    db.execute(ddl)
            if db.execute(f'PRAGMA {quote(schema)}.integrity_check').fetchone()[0]!='ok':
                raise ValueError(f'SQLite integrity check failed for {schema}; reset rolled back.')
    _drop_sqlite_objects(db,'star')


def _validate_restored(db, manifest):
    actual={}
    for schema in SCHEMAS:
        if db.backend=='postgres':
            names=[row['tablename'] for row in db.rows('SELECT tablename FROM pg_tables WHERE schemaname=?',(schema,))]
        else:
            names=[row['name'] for row in db.rows(f"SELECT name FROM {quote(schema)}.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for name in names:
            actual[f'{schema}.{name}']=db.execute(f'SELECT count(*) FROM {quote(schema)}.{quote(name)}').fetchone()[0]
    if actual!=manifest['tables']:
        raise ValueError('Restored AdventureWorks tables or row counts differ from the original; reset rolled back.')


def reset_adventureworks(*, backend=None, directory=None, baseline=None):
    """Restore source schemas, remove scenario/custom source tables, and clear the star.

    The caller must obtain explicit UI/CLI confirmation. The function always uses
    the original bundled snapshot, independently of the other backend's live data.
    Validation failures roll back the complete database operation.
    """
    backend=backend or database_backend()
    manifest=baseline_status(backend,baseline)
    archive=Path(baseline or BASELINE)/f'original-{backend}.zip'
    with zipfile.ZipFile(archive) as bundle:
        # Disable SQLite FK enforcement only for this connection while replacing schemas.
        # Full original schema/data integrity is verified before the transaction commits.
        with managed_database(backend,directory,foreign_keys=False) as db:
            if backend=='postgres':
                _restore_postgres(db,bundle)
            else:
                _restore_sqlite(db,bundle)
            _validate_restored(db,manifest)
    return dict(backend=backend,tables=len(manifest['tables']),rows=manifest['total_rows'],star_cleared=True)
