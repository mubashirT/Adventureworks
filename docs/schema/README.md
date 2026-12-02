# AdventureWorks database schema

Generated from the running PostgreSQL database's catalogs: **69 tables, 469 columns, 90 foreign keys**. Views are excluded. `dbo.awbuildversion` has no foreign keys.

[Complete diagram — all tables and foreign keys](complete.svg) · [Editable Mermaid](complete.mmd) · [Catalog metadata](catalog.json)

![Core relationship overview](overview.png)

The overview shows 11 central tables and 10 of the 90 relationships. Open the complete SVG to zoom into the full database. The complete diagram shows primary and foreign key columns; schema diagrams show every column in their own schema, plus related tables from other schemas.

| Schema | Tables | Full column detail | Editable source |
| --- | ---: | --- | --- |
| `person` | 13 | [Diagram](person.svg) | [Mermaid](person.mmd) |
| `humanresources` | 6 | [Diagram](humanresources.svg) | [Mermaid](humanresources.mmd) |
| `production` | 25 | [Diagram](production.svg) | [Mermaid](production.mmd) |
| `purchasing` | 5 | [Diagram](purchasing.svg) | [Mermaid](purchasing.mmd) |
| `sales` | 19 | [Diagram](sales.svg) | [Mermaid](sales.mmd) |
| `dbo` | 1 | [Diagram](dbo.svg) | [Mermaid](dbo.mmd) |

Arrows point from a foreign key to its referenced table. **PK** = primary key; **FK** = foreign key; **?** = nullable, including domain nullability. Hover over an SVG relationship for the constraint name and complete column mapping. A multi-column foreign key is one edge, attached at its first column. Related tables outside the selected schema are marked **external** and show key columns. Colors identify schemas.

Mermaid uses crow's-foot notation: referenced parent cardinality follows foreign-key nullability, and child cardinality follows declared uniqueness. Parent participation is optional because a foreign key alone does not require a parent to have children. Solid lines denote identifying relationships; dotted lines denote other relationships. The catalog JSON includes unique constraints and defaults.

Regenerate after changing the database (requires Python 3, Graphviz, and Docker):

```sh
python3 scripts/diagram.py --context orbstack
```

The generator reads schema metadata only and does not modify the database. Each `.dot` file is editable Graphviz source.
