#!/usr/bin/env python3
"""Generate AdventureWorks ER diagrams directly from PostgreSQL's catalog."""
import argparse
from collections import Counter
import html
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/schema'
SCHEMAS = ('person', 'humanresources', 'production', 'purchasing', 'sales', 'dbo')
COLORS = dict(zip(SCHEMAS, ('#e0f2fe', '#ede9fe', '#dcfce7', '#ffedd5', '#fce7f3', '#f1f5f9')))
CATALOG_SQL = """
WITH tables AS (
  SELECT c.oid, n.nspname AS schema, c.relname AS name
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE c.relkind IN ('r', 'p') AND n.nspname IN
    ('person', 'humanresources', 'production', 'purchasing', 'sales', 'dbo')
), keys AS (
  SELECT k.conrelid, k.contype, k.conname, k.conkey,
    ARRAY(SELECT a.attname FROM unnest(k.conkey) WITH ORDINALITY x(num, position)
      JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = x.num
      ORDER BY x.position) AS columns
  FROM pg_constraint k WHERE k.contype IN ('p', 'u', 'f')
)
SELECT json_build_object(
  'database', current_database(),
  'tables', (SELECT json_agg(json_build_object(
    'id', t.schema || '.' || t.name, 'schema', t.schema, 'name', t.name,
    'columns', (SELECT json_agg(json_build_object(
      'name', a.attname, 'type', format_type(a.atttypid, a.atttypmod),
      'nullable', NOT (a.attnotnull OR typ.typnotnull),
      'default', pg_get_expr(d.adbin, d.adrelid),
      'primary', EXISTS(SELECT 1 FROM keys k WHERE k.conrelid=t.oid AND k.contype='p' AND a.attnum=ANY(k.conkey)),
      'foreign', EXISTS(SELECT 1 FROM keys k WHERE k.conrelid=t.oid AND k.contype='f' AND a.attnum=ANY(k.conkey))
    ) ORDER BY a.attnum) FROM pg_attribute a
      JOIN pg_type typ ON typ.oid=a.atttypid
      LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
      WHERE a.attrelid=t.oid AND a.attnum>0 AND NOT a.attisdropped),
    'unique_keys', (SELECT coalesce(json_agg(k.columns), '[]') FROM keys k
      WHERE k.conrelid=t.oid AND k.contype IN ('p', 'u'))
  ) ORDER BY t.schema, t.name) FROM tables t),
  'relationships', (SELECT json_agg(json_build_object(
    'name', k.conname, 'child', src.schema || '.' || src.name,
    'parent', dst.schema || '.' || dst.name,
    'columns', ARRAY(SELECT a.attname FROM unnest(k.conkey) WITH ORDINALITY x(num, position)
      JOIN pg_attribute a ON a.attrelid=k.conrelid AND a.attnum=x.num ORDER BY x.position),
    'referenced_columns', ARRAY(SELECT a.attname FROM unnest(k.confkey) WITH ORDINALITY x(num, position)
      JOIN pg_attribute a ON a.attrelid=k.confrelid AND a.attnum=x.num ORDER BY x.position),
    'validated', k.convalidated
  ) ORDER BY src.schema, src.name, k.conname)
  FROM pg_constraint k JOIN tables src ON src.oid=k.conrelid
    JOIN tables dst ON dst.oid=k.confrelid WHERE k.contype='f')
);
"""


def quote(value):
    return json.dumps(str(value), ensure_ascii=False)


def alias(value):
    return re.sub(r'\W', '_', value)


def graph(tables, relationships, *, detail=False, overview=False, focus=None):
    title = 'AdventureWorks · ' + (focus or ('Core relationships' if overview else 'Complete schema'))
    subtitle = f'{len(tables)} tables · {len(relationships)} foreign keys'
    lines = ['digraph AdventureWorks {',
             f'graph [rankdir={"TB" if overview else "LR"}, bgcolor="white", pad=0.35, nodesep=0.35, ranksep=1.0, splines=polyline, compound=true, fontname="Helvetica", fontsize=22, labelloc=t, label={quote(title + chr(10) + subtitle)}];',
             'node [shape=plain, fontname="Helvetica", fontsize=11];',
             'edge [color="#94a3b8", penwidth=1.0, arrowsize=0.65, fontname="Helvetica", fontsize=10];']
    for schema in SCHEMAS:
        members = [t for t in tables.values() if t['schema'] == schema]
        if not members:
            continue
        lines += [f'subgraph cluster_{schema} {{', f'label={quote(schema)}; fontsize=16; color="#cbd5e1"; style="rounded"; margin=18;']
        for table in members:
            external = focus and schema != focus
            header = html.escape(table['id']) + (' (external)' if external else '')
            body = [f'<TR><TD COLSPAN="3" BGCOLOR="{COLORS[schema]}" ALIGN="LEFT"><B>{header}</B></TD></TR>']
            if not overview:
                for col in table['columns']:
                    if not detail or external:
                        if not (col['primary'] or col['foreign']):
                            continue
                    flags = ','.join(k for k, active in [('PK', col['primary']), ('FK', col['foreign'])] if active)
                    body.append(f'<TR><TD PORT="in_{alias(col["name"])}" ALIGN="LEFT">{flags}</TD><TD ALIGN="LEFT">{html.escape(col["name"])}</TD><TD PORT="out_{alias(col["name"])}" ALIGN="LEFT"><FONT COLOR="#475569">{html.escape(col["type"])}{" ?" if col["nullable"] else ""}</FONT></TD></TR>')
                if not detail:
                    remaining = sum(not (c['primary'] or c['foreign']) for c in table['columns'])
                    if remaining:
                        body.append(f'<TR><TD COLSPAN="3" ALIGN="LEFT"><FONT COLOR="#64748b">+ {remaining} other columns</FONT></TD></TR>')
            label = '<TABLE BORDER="1" COLOR="#cbd5e1" BGCOLOR="white" CELLBORDER="0" CELLSPACING="0" CELLPADDING="5">' + ''.join(body) + '</TABLE>'
            lines.append(f'{quote(table["id"])} [id={quote("table_" + alias(table["id"]))}, label=<{label}>, tooltip={quote(table["id"] + ": " + str(len(table["columns"])) + " columns")}];')
        lines.append('}')
    for index, rel in enumerate(relationships):
        tooltip = rel['child'] + '(' + ', '.join(rel['columns']) + ') → ' + rel['parent'] + '(' + ', '.join(rel['referenced_columns']) + ')'
        # Attach a multi-column key as one constraint edge; the tooltip lists all columns.
        src = quote(rel['child']) + (':out_' + alias(rel['columns'][0]) + ':e' if not overview else '')
        dst = quote(rel['parent']) + (':in_' + alias(rel['referenced_columns'][0]) + ':w' if not overview else '')
        lines.append(f'{src} -> {dst} [id="fk_{index}", tooltip={quote(rel["name"] + ": " + tooltip)}];')
    lines.append('}')
    return '\n'.join(lines) + '\n'


def mermaid(tables, relationships):
    lines = ['erDiagram', '    direction LR']
    for table in tables.values():
        lines.append(f'    {alias(table["id"])}["{table["id"]}"] {{')
        for col in table['columns']:
            kind = re.sub(r'[^a-zA-Z0-9_]', '_', col['type']).strip('_')
            keys = ','.join(k for k, active in [('PK', col['primary']), ('FK', col['foreign'])] if active)
            nullable = 'nullable' if col['nullable'] else 'required'
            lines.append(f'        {kind} {alias(col["name"])} {keys} "{nullable}"')
        lines.append('    }')
    for rel in relationships:
        child = tables[rel['child']]
        optional = any(c['nullable'] for c in child['columns'] if c['name'] in rel['columns'])
        unique = any(set(key).issubset(set(rel['columns'])) for key in child['unique_keys'])
        parent_end = '|o' if optional else '||'
        child_end = 'o|' if unique else 'o{'
        primary_key = {c['name'] for c in child['columns'] if c['primary']}
        identifying = set(rel['columns']).issubset(primary_key)
        connector = '--' if identifying else '..'
        lines.append(f'    {alias(rel["parent"])} {parent_end}{connector}{child_end} {alias(rel["child"])} : "{", ".join(rel["columns"])}"')
    return '\n'.join(lines) + '\n'


def write_graph(name, tables, relationships, **options):
    dot = OUT / f'{name}.dot'
    dot.write_text(graph(tables, relationships, **options))
    subprocess.run(['dot', '-Tsvg', str(dot), '-o', str(OUT / f'{name}.svg')], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--context', default='orbstack')
    parser.add_argument('--catalog', type=Path, help='Render an existing catalog JSON instead of querying PostgreSQL')
    args = parser.parse_args()
    if args.catalog:
        metadata = json.loads(args.catalog.read_text())
    else:
        result = subprocess.run(['docker', '--context', args.context, 'compose', 'exec', '-T', 'postgres',
            'psql', '-X', '-U', 'postgres', '-d', 'adventureworks', '-At', '-v', 'ON_ERROR_STOP=1', '-c', CATALOG_SQL],
            cwd=ROOT, check=True, capture_output=True, text=True)
        metadata = json.loads(result.stdout)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'catalog.json').write_text(json.dumps(metadata, indent=2) + '\n')
    tables = {t['id']: t for t in metadata['tables']}
    relationships = metadata['relationships']
    (OUT / 'complete.mmd').write_text(mermaid(tables, relationships))
    write_graph('complete', tables, relationships)
    core = {'person.person', 'sales.customer', 'sales.salesorderheader', 'sales.salesorderdetail', 'sales.specialofferproduct',
            'production.product', 'production.productsubcategory', 'production.productcategory',
            'purchasing.vendor', 'purchasing.purchaseorderheader', 'purchasing.purchaseorderdetail'}
    core_tables = {key: table for key, table in tables.items() if key in core}
    core_rels = [r for r in relationships if r['child'] in core and r['parent'] in core]
    write_graph('overview', core_tables, core_rels, overview=True)
    subprocess.run(['dot', '-Tpng', '-Gdpi=110', str(OUT / 'overview.dot'), '-o', str(OUT / 'overview.png')], check=True)
    sections = []
    for schema in SCHEMAS:
        ids = {key for key, table in tables.items() if table['schema'] == schema}
        rels = [r for r in relationships if r['child'] in ids or r['parent'] in ids]
        neighbors = ids | {r[end] for r in rels for end in ['child', 'parent']}
        subset = {key: value for key, value in tables.items() if key in neighbors}
        write_graph(schema, subset, rels, detail=True, focus=schema)
        (OUT / f'{schema}.mmd').write_text(mermaid(subset, rels))
        sections.append(f'| `{schema}` | {len(ids)} | [Diagram]({schema}.svg) | [Mermaid]({schema}.mmd) |')
    total_columns = sum(len(t['columns']) for t in tables.values())
    readme = f'''# AdventureWorks database schema

Generated from the running PostgreSQL database's catalogs: **{len(tables)} tables, {total_columns} columns, {len(relationships)} foreign keys**. Views are excluded. `dbo.awbuildversion` has no foreign keys.

[Complete diagram — all tables and foreign keys](complete.svg) · [Editable Mermaid](complete.mmd) · [Catalog metadata](catalog.json)

![Core relationship overview](overview.png)

The overview shows {len(core_tables)} central tables and {len(core_rels)} of the {len(relationships)} relationships. Open the complete SVG to zoom into the full database. The complete diagram shows primary and foreign key columns; schema diagrams show every column in their own schema, plus related tables from other schemas.

| Schema | Tables | Full column detail | Editable source |
| --- | ---: | --- | --- |
''' + '\n'.join(sections) + '''

Arrows point from a foreign key to its referenced table. **PK** = primary key; **FK** = foreign key; **?** = nullable, including domain nullability. Hover over an SVG relationship for the constraint name and complete column mapping. A multi-column foreign key is one edge, attached at its first column. Related tables outside the selected schema are marked **external** and show key columns. Colors identify schemas.

Mermaid uses crow's-foot notation: referenced parent cardinality follows foreign-key nullability, and child cardinality follows declared uniqueness. Parent participation is optional because a foreign key alone does not require a parent to have children. Solid lines denote identifying relationships; dotted lines denote other relationships. The catalog JSON includes unique constraints and defaults.

Regenerate after changing the database (requires Python 3, Graphviz, and Docker):

```sh
python3 scripts/diagram.py --context orbstack
```

The generator reads schema metadata only and does not modify the database. Each `.dot` file is editable Graphviz source.
'''
    (OUT / 'README.md').write_text(readme)
    counts = Counter(t['schema'] for t in tables.values())
    print(json.dumps({'tables': len(tables), 'columns': total_columns, 'foreign_keys': len(relationships), 'schemas': counts, 'output': str(OUT)}))


if __name__ == '__main__':
    main()
