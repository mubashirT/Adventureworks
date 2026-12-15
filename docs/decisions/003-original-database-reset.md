# ADR-003: Restore immutable AdventureWorks baselines transactionally

## Status
Accepted

## Date
2026-12-09

## Context
Users need to undo fake sales, moves, pricing updates, and source schema changes on either backend. The live SQLite files and PostgreSQL database can both be modified, so neither is a trustworthy reset source. Cloud deployments may not have the original ignored CSV folder, Docker, Git, or PostgreSQL command-line tools.

## Decision
Ship separate compressed original SQLite and PostgreSQL baselines under `assets/reset`, with an external SHA-256 manifest and expected counts. Validate the selected archive before opening a write transaction. The SQLite bundle comes from committed files checked against their original export hashes; the PostgreSQL bundle contains the original prepared installer/CSV/verification files.

Restore only the selected backend. PostgreSQL drops/recreates the AdventureWorks source schemas, convenience-view schemas, and original public domains, and streams COPY data through psycopg in one transaction. Existing required extensions are reused. SQLite recreates the original tables/indexes and streams data from the pristine files into attached live source schemas under one multi-file transaction. Foreign-key checks are disabled only for that SQLite reset connection during schema replacement. Both paths verify the exact table set/counts before committing; PostgreSQL also runs the original binary, text, and view verification SQL.

Drop/clear the derived star schema too, since it can otherwise retain references to removed test customers or stale prices. Source-side scenario history is removed as part of restoring the original 69 tables. UI confirmation or CLI `--yes` is mandatory at the entry points, while tests use disposable databases.

## Consequences
Reset works independently of the other backend and needs no network download or external process at runtime. The repository gains approximately 50 MB of compressed runtime assets. Failed restore or validation rolls back existing schema/data. PostgreSQL reset needs schema/domain ownership and extension privileges if extensions are absent. Source dependent objects can be removed by PostgreSQL CASCADE. Unrelated schemas are not rebuilt. SQLite logical content is restored; physical page layout and exported file hashes may differ from the original archived files. Active queries may wait on reset locks, and resets must not overlap the separate SQLite export script.
