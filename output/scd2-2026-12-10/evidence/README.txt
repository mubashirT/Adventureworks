AdventureWorks SCD Type 2 - live PostgreSQL test, 10 December 2026 (Asia/Karachi)

Start here:
  global_comparison.csv - full star totals before/after the partial load and exact deltas
  customer_comparison.csv - four customers, old/new totals and changes
  regional_comparison.csv - only regional report groups changed by the six test sales
  customer_versions.csv - effective dates, current flags and actual surrogate keys
  test_sales.csv - six inserted sales and their resolved historical regions
  verification_checks.csv - all 24 validation checks

Full snapshots:
  baseline_facts.csv / after_facts.csv - all stored facts, ordered by order_id/line_number
  regional_before.csv / regional_after.csv - full-database region/quarter/category reports
  cohort_before.csv / cohort_after.csv - detailed selected-customer old/new reports
  baseline_totals.json / staged_totals_before_partial.json / after_totals.json

Audit:
  evidence.json - complete exact results, checks and deterministic fact fingerprints
  execution.json - action log and timestamps, including actual source IDs
  report-queries.sql - read-only PostgreSQL reporting queries
  changed_baseline_facts.json - [] means every baseline fact remained unchanged
  files-sha256.json - checksums of these evidence files

The run added two customers, six one-line orders and two dated California-to-Texas
moves to the actual configured PostgreSQL AdventureWorks database. Those changes
remain available for inspection. SQLite was not changed. Product prices/costs
were not altered in this run. Money remains in stored source units; no FX
conversion is applied. Displayed PDF amounts are rounded; these files preserve
exact PostgreSQL NUMERIC values. Test business dates are February-August 2026;
the source actions were entered on December 10. A full load established the
baseline. The first partial load inserted 6 facts and reconciled 11 existing
2026 facts; the repeat inserted 0 and reconciled 17 without changing any values.
