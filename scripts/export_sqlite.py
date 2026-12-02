#!/usr/bin/env python3
"""Export a consistent read-only PostgreSQL snapshot into SQLite schema files."""
from datetime import date, datetime, time, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psycopg
from psycopg import sql
from query_runner import SCHEMAS, connection_settings, open_sqlite
from scripts.diagram import CATALOG_SQL


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def value(item):
    if isinstance(item, (datetime, date, time)):
        return item.isoformat(sep=" ") if isinstance(item, datetime) else item.isoformat()
    if isinstance(item, (Decimal, UUID)):
        return str(item)
    if isinstance(item, memoryview):
        return bytes(item)
    return item


def main():
    destination = ROOT / "sqlite"
    with tempfile.TemporaryDirectory(prefix="aw-sqlite-", dir=ROOT) as temporary:
        staging = Path(temporary)
        databases = {schema: sqlite3.connect(staging / f"{schema}.sqlite3") for schema in SCHEMAS}
        counts = {}
        try:
            with psycopg.connect(**connection_settings()) as source:
                source.isolation_level = psycopg.IsolationLevel.REPEATABLE_READ
                source.read_only = True
                metadata = source.execute(CATALOG_SQL).fetchone()[0]
                for table in metadata["tables"]:
                    schema, name = table["schema"], table["name"]
                    db = databases[schema]
                    types = dict(source.execute("""SELECT a.attname, format_type(COALESCE(NULLIF(t.typbasetype,0), a.atttypid), NULL)
                        FROM pg_attribute a JOIN pg_type t ON t.oid=a.atttypid
                        WHERE a.attrelid=%s::regclass AND a.attnum>0 AND NOT a.attisdropped""", (table["id"],)).fetchall())
                    definitions = []
                    for column in table["columns"]:
                        kind = types[column["name"]]
                        affinity = "INTEGER" if kind in ("smallint", "integer", "bigint", "boolean") else "NUMERIC" if kind in ("numeric", "real", "double precision") else "BLOB" if kind == "bytea" else "TEXT"
                        definitions.append(quote(column["name"]) + " " + affinity + (" NOT NULL" if not column["nullable"] else ""))
                    primary = [c["name"] for c in table["columns"] if c["primary"]]
                    if primary:
                        definitions.append("PRIMARY KEY (" + ",".join(map(quote, primary)) + ")")
                    db.execute(f"CREATE TABLE {quote(name)} ({','.join(definitions)})")
                    count = 0
                    with source.cursor(name="sqlite_export") as cursor:
                        cursor.execute(sql.SQL("SELECT * FROM {}.{}").format(sql.Identifier(schema), sql.Identifier(name)))
                        while batch := cursor.fetchmany(5000):
                            db.executemany(f"INSERT INTO {quote(name)} VALUES ({','.join('?' for _ in table['columns'])})", [tuple(map(value, row)) for row in batch])
                            count += len(batch)
                    counts[table["id"]] = count
                    for index, columns in enumerate(table["unique_keys"]):
                        db.execute(f"CREATE UNIQUE INDEX {quote(name+'_unique_'+str(index))} ON {quote(name)} ({','.join(map(quote,columns))})")
                    for index, rel in enumerate(metadata["relationships"]):
                        if rel["child"] == table["id"]:
                            db.execute(f"CREATE INDEX {quote(name+'_fk_'+str(index))} ON {quote(name)} ({','.join(map(quote,rel['columns']))})")
                for db in databases.values():
                    db.commit()
                    assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                    db.close()
            check = open_sqlite(staging)
            try:
                for table, count in counts.items():
                    schema, name = table.split('.')
                    assert check.execute(f"SELECT count(*) FROM {quote(schema)}.{quote(name)}").fetchone()[0] == count
                for rel in metadata["relationships"]:
                    child = '.'.join(map(quote, rel['child'].split('.')))
                    parent = '.'.join(map(quote, rel['parent'].split('.')))
                    nonnull = ' AND '.join(f'c.{quote(c)} IS NOT NULL' for c in rel['columns'])
                    match = ' AND '.join(f'p.{quote(p)}=c.{quote(c)}' for c,p in zip(rel['columns'],rel['referenced_columns']))
                    assert check.execute(f'SELECT count(*) FROM {child} c WHERE {nonnull} AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE {match})').fetchone()[0] == 0, rel['name']
            finally:
                check.close()
            files = {p.name: {'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()} for p in staging.glob('*.sqlite3')}
            manifest = {'exported_at': datetime.now(timezone.utc).isoformat(), 'tables': counts, 'total_rows': sum(counts.values()), 'foreign_keys_checked': len(metadata['relationships']), 'files': files}
            (staging/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
            destination.mkdir(exist_ok=True)
            for path in staging.iterdir():
                path.replace(destination/path.name)
            print(f"Exported {len(counts)} tables / {sum(counts.values()):,} rows; all foreign-key relationships verified.")
        finally:
            for db in databases.values():
                db.close()


if __name__ == '__main__':
    main()
