# AdventureWorks SQLite snapshot

These six files are a deployable, read-only snapshot of the PostgreSQL base tables. Include this directory in GitHub when hosting the app. No Docker or PostgreSQL connection is needed to query them.

The runner attaches each file under its schema name, so joins such as `sales.salesorderdetail` to `production.product` work without rewriting table names. The app opens files read-only, allows a single results statement, and blocks writes and connection-changing commands.

`manifest.json` records all 69 table row counts, the 759,240-row total, file sizes and SHA-256 hashes. Export verified SQLite integrity and all 90 PostgreSQL foreign-key relationships. Primary keys, unique indexes, and indexes on foreign-key columns are copied. Cross-schema foreign-key constraints are not enforced by SQLite; source constraints, triggers, defaults, serial behavior, PostgreSQL views, and materialized views are not migrated. This is a practice data snapshot, not a replacement PostgreSQL server.

Dates and UUIDs are text, booleans are 0/1, and binary values remain BLOBs. Decimal values use SQLite NUMERIC affinity and may become floating point, so currency aggregates can have rounding differences. CTEs and window functions work; PostgreSQL casts, date/interval operations, regex operators, and XML functions need SQLite equivalents. SQL Server functions appearing in some exercise prompts also need equivalents. The app selects a SQLite-specific solution for each exercise and registers REGEXP using Python regex. Arbitrary edited SQL is not translated automatically.

Refresh from the local PostgreSQL container:

```sh
uv run python scripts/export_sqlite.py
```

The exporter uses a consistent read-only PostgreSQL transaction and stages and verifies all files before replacing the snapshot. Do not refresh it while serving SQLite queries. Commit the regenerated files and manifest together. Local PostgreSQL changes do not automatically appear in this snapshot.

The optional **Week 2: Dimensional Modeling → Data management** page now opens dedicated write connections
for Faker source inserts and full/partial star loads. Practice SQL queries remain read-only.
Star tables live in a generated `star.sqlite3` file, attached as `star` when present.
Source inserts change these snapshot files and invalidate the original manifest counts/hashes.
See [data management](../docs/data-management.md) for disposable-copy CLI examples and storage limits.
