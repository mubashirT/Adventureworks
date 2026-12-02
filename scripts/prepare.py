#!/usr/bin/env python3
"""Convert Microsoft's supplied bulk files without modifying the originals."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    out = ROOT / "data"
    out.mkdir(exist_ok=True)
    sql = (ROOT / "vendor/install.sql").read_text(encoding="utf-8")
    original = (source / "instawdb.sql").read_text(encoding="utf-8-sig")

    # The port substitutes old hardcoded reviews; import the user's actual reviews.
    start = sql.index("-- This doesn't work:")
    end = sql.index("SELECT 'Copying data into Production.ScrapReason';", start)
    sql = sql[:start] + "\\copy Production.ProductReview FROM 'ProductReview.csv' DELIMITER E'\\t' CSV;\n\n" + sql[end:]
    # Keep the computed values present in the source snapshot.
    computed = {"OrganizationLevel", "DocumentLevel", "StockedQty", "LineTotal", "TotalDue", "AccountNumber", "SalesOrderNumber"}
    sql = re.sub(r"^ALTER TABLE ([\w.]+) DROP COLUMN (\w+);$",
                 lambda m: "-- Retained imported " + m[2] if m[2] in computed else m[0], sql, flags=re.M)
    sql = sql.replace("SET CLIENT_ENCODING=latin1;", "SET CLIENT_ENCODING='UTF8';")
    sql = "SET statement_timeout = '120s';\n" + sql
    sql += '''
CREATE SCHEMA dbo;
CREATE TABLE dbo.awbuildversion (
    systeminformationid smallint PRIMARY KEY,
    "Database Version" varchar(25) NOT NULL,
    versiondate timestamp NOT NULL,
    modifieddate timestamp NOT NULL
);
\\copy dbo.awbuildversion FROM 'AWBuildVersion.csv' DELIMITER E'\t' CSV;
-- Explicit COPY IDs do not advance serial sequences.
DO $$
DECLARE col record; seq text; highest bigint;
BEGIN
  FOR col IN SELECT table_schema, table_name, column_name
             FROM information_schema.columns WHERE column_default LIKE 'nextval(%'
  LOOP
    seq := pg_get_serial_sequence(format('%I.%I', col.table_schema, col.table_name), col.column_name);
    EXECUTE format('SELECT max(%I) FROM %I.%I', col.column_name, col.table_schema, col.table_name) INTO highest;
    PERFORM setval(seq::regclass, COALESCE(highest, 1), highest IS NOT NULL);
  END LOOP;
END $$;
ANALYZE;
'''

    tables = {}
    schema = None
    for match in re.finditer(r"CREATE SCHEMA (\w+)|CREATE TABLE (\w+)\(\n(.*?)(?=\n  \))", sql, re.S):
        if match[1]:
            schema = match[1]
        else:
            columns = []
            for line in match[3].splitlines():
                m = re.match(r'    ("?\w+"?) (\w+|"\w+")', line)
                if m and m[1].upper() != 'CONSTRAINT':
                    columns.append((m[1], m[2].lower()))
            tables[f"{schema}.{match[2]}".lower()] = columns
    manifest = []
    content_checks = []
    for table, filename in re.findall(r"^\\copy ([\w.]+) FROM '(?:\./)?([^']+)'", sql, re.M):
        file = source / filename
        raw = file.read_bytes()
        text = raw.decode("utf-8-sig")
        columns = tables.get(table.lower())
        if table.lower() == 'dbo.awbuildversion':
            columns = [('id', 'smallint'), ('version', 'varchar'), ('versiondate', 'timestamp'), ('modifieddate', 'timestamp')]
        if not columns:
            raise ValueError(f"No columns found for {table}")
        bulk = re.search(r"BULK INSERT \[\w+\]\.\[\w+\] FROM '\$\(SqlSamplesSourceDataPath\)" + re.escape(filename) + r"'.*?\);", original, re.S)
        pipes = bulk and "FIELDTERMINATOR = '+|'" in bulk[0]
        if pipes:
            records = re.split(r"&\|\r?\n", text)
            records = [record for record in records if record]
            rows = [record.split('+|') for record in records]
        else:
            # ProductReview contains literal newlines inside its comments column.
            rows, pending = [], ''
            for line in text.splitlines(keepends=True):
                pending += line
                parts = pending.rstrip('\r\n').split('\t')
                if len(parts) >= len(columns):
                    rows.append(parts)
                    pending = ''
            if pending:
                raise ValueError(f"Incomplete final record: {filename}")
        with (out / filename).open('w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter='\t', lineterminator='\n')
            for row in rows:
                if len(row) != len(columns):
                    raise ValueError(f"{filename}: expected {len(columns)} fields, got {len(row)}")
                for i, (name, kind) in enumerate(columns):
                    if '\x00' in row[i]:
                        if filename == 'Document.csv' and i == 0 and row[i] == '\x00':
                            row[i] = '00'  # SQL Server hierarchyid root.
                        elif filename == 'Document.csv' and name.lower() == 'fileextension' and row[i] == '\x00':
                            row[i] = ''
                        else:
                            raise ValueError(f"Unexpected NUL: {filename}.{name}")
                    if kind == 'bytea' and row[i]:
                        bytes.fromhex(row[i])  # Reject malformed binary data.
                        row[i] = '\\x' + row[i]
                writer.writerow(row)
        # Compare raw binary bytes with PostgreSQL, including NULL positions.
        key_columns = {'Address.csv': 'AddressID', 'ProductPhoto.csv': 'ProductPhotoID', 'Document.csv': 'rowguid'}
        if filename in key_columns:
            key_name = key_columns[filename]
            key_index = next(i for i, col in enumerate(columns) if col[0] == key_name)
            ordered = sorted(rows, key=lambda row: row[key_index].lower() if key_name == 'rowguid' else int(row[key_index]))
            for i, (name, kind) in enumerate(columns):
                if kind == 'bytea':
                    hashes = [hashlib.md5(bytes.fromhex(row[i][2:])).hexdigest() if row[i] else '-' for row in ordered]
                    expected = hashlib.md5(','.join(hashes).encode()).hexdigest()
                    content_checks.append(f"IF (SELECT md5(string_agg(coalesce(md5({name}), '-'), ',' ORDER BY {key_name})) FROM {table}) <> '{expected}' THEN RAISE EXCEPTION 'Binary mismatch: {table}.{name}'; END IF;")
        if filename == 'ProductReview.csv':
            for row in rows:
                expected = hashlib.md5(row[6].encode()).hexdigest()
                content_checks.append(f"IF (SELECT md5(comments) FROM production.productreview WHERE productreviewid = {int(row[0])}) <> '{expected}' THEN RAISE EXCEPTION 'Product review text mismatch'; END IF;")
        manifest.append({'table': table.lower(), 'file': filename, 'rows': len(rows), 'source_sha256': hashlib.sha256(raw).hexdigest()})
    supplied = {p.name for p in source.glob('*.csv')}
    if supplied != {r['file'] for r in manifest}:
        raise ValueError(f"Unaccounted files: {supplied - {r['file'] for r in manifest}}")
    (out / 'install.sql').write_text(sql, encoding='utf-8')
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    checks = ['DO $$ BEGIN']
    for entry in manifest:
        table, count = entry['table'], entry['rows']
        checks.append(f"IF (SELECT count(*) FROM {table}) <> {count} THEN RAISE EXCEPTION 'Row count mismatch: {table}'; END IF;")
    checks.extend(content_checks)
    checks.append("END $$;")
    checks.append('''DO $$
DECLARE relation record;
BEGIN
  FOR relation IN SELECT n.nspname, c.relname FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('v', 'm') AND n.nspname IN
      ('person', 'humanresources', 'production', 'purchasing', 'sales', 'pe', 'hr', 'pr', 'pu', 'sa')
  LOOP
    EXECUTE format('SELECT * FROM %I.%I LIMIT 1', relation.nspname, relation.relname);
  END LOOP;
END $$;''')
    (out / 'verify.sql').write_text('\n'.join(checks) + '\n')
    print(f"Prepared {len(manifest)} tables, {sum(r['rows'] for r in manifest):,} rows in {out}")


if __name__ == '__main__':
    main()
