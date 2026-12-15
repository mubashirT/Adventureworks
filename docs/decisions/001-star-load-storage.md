# ADR-001: Transactional star loads beside AdventureWorks

## Status
Accepted

## Date
2026-12-07

## Context
The course app has PostgreSQL and attached SQLite source schemas and a read-only practice editor. Learners need to generate source events, rebuild the star schema, reconcile subsets, and clear destination data without clearing AdventureWorks.

## Decision
Use dedicated management connections, with PostgreSQL destination tables in `star` and SQLite destination tables in a separate attached file. Keep the practice editor read-only. A PostgreSQL schema keeps source extraction and destination writes in one transaction using existing connection settings; a second PostgreSQL database would require another connection and cross-database coordination. SQLite uses a file-backed coordinator and rollback journals for attached-file atomicity.

Full loads replace the star snapshot. Partial loads upsert source business keys, optionally by order date, without a persistent watermark. This makes deliberate backfills and repeated classroom experiments predictable. Customer history records observations, since the source snapshot cannot reproduce historical moves. Document that rebuilding discards observed history and that deletes need full reconciliation. Generate coherent sales events using valid existing reference rows rather than guessing values for arbitrary source constraints.

## Consequences
No new database server configuration is required. Source generation and star writes roll back on failure, while the editor stays read-only. Full and partial loads share transformation logic across backends. Date-based selection must be widened to pick up older corrections; it is not CDC. Shared source locks can briefly block PostgreSQL writers, and SQLite management operations require writable, persistent local files.
