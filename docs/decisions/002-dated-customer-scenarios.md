# ADR-002: Preserve dated customer moves and scenario sale costs in the source

## Status
Accepted; extends ADR-001's observation-only history model for explicit scenarios.

## Date
2026-12-08

## Context
The California Q1/Texas Q3 exercise needs dated moves and repeat sales that remain correct even if both happen between loads. Detecting a move only at load time cannot reproduce a business effective date, and rebuilding from current product costs can change past margins.

## Decision
Record scenario address snapshots in `sales.customeraddresshistory` and per-order-line cost snapshots in `sales.scenariosalecost`. Portable DDL lives in `migrations/002_customer_scenarios.sql`. Both tables are source-side so full star rebuilds and star truncation retain the evidence needed to reconstruct the scenario.

Moves use a supplied effective date, preserve old shared address rows and order addresses, update only the selected person's links, and record their new territory. Dates are start-inclusive; moves must be chronological and later than existing sales to avoid silently rewriting completed business events. Sales can be entered late and resolve address versions by order date. Product pricing changes update current values; scenario sales freeze the cost current at entry time.

The loader restores dated customer versions using stable `(customer_id, effective_date)` keys. Authoritative source history can correct a previously loaded scenario fact's customer attribution, while unmanaged facts retain observation-based attribution. Old observation-only versions referenced by facts remain as empty intervals until their facts are reconciled; new attribution selects only valid dated intervals.

## Consequences
The experiment works with partial and full loads on PostgreSQL and SQLite without requiring a load between every step. Previously unobserved source changes still cannot be reconstructed. These controls are a deliberate scenario event history rather than general CDC. Product changes do not invent historical cost ranges. Regional reports expose home state separately from credited territory, which can remain the same across a move.
