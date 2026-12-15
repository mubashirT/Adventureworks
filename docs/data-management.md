# AdventureWorks data management

Open **Week 2: Dimensional Modeling → Data management** in Streamlit. Select PostgreSQL or SQLite independently of the practice page's configured backend. Install dependencies with `uv sync` first.

## Add fake source data

The page has four steps: **Create customers → Record a sale → Move customer → Load & compare**. Choose the database at the top. Customer, product and state selectors show names; you do not need to copy IDs or enter state/country codes. New customers are selected automatically and the same selection applies to sales, moves and reports. Customer choices list the latest 1,000 fake customers and are separate for PostgreSQL and SQLite. Use **Refresh customers and products** to pick up changes made elsewhere.

In **Create customers**, choose how many (default one) and a starting state/province (default California). **Optional settings** contains the Faker seed and initial-order option. By default, creation adds a business entity, person, email, address link, and customer without an order. The CLI retains its original behavior of creating an initial order unless `--customers-only` is supplied. Existing valid initial addresses and product/offer pairs are reused. UUIDs and IDs remain unique across repeated runs; seeds control generated names and quantities, not IDs or UUIDs.

Writes are transactional. The practice SQL editor remains read-only. Generating data does not automatically load the star schema. PostgreSQL and SQLite source data are independent. SQLite generation changes the snapshot files, so `manifest.json` describes the original export and its counts and hashes no longer match after generation. Use a copy of `sqlite/` for disposable experiments. Refreshing the export replaces SQLite source changes.

## Full and partial star loads

The tables are `star.dimcustomer`, `star.dimproduct`, `star.dimterritory`, `star.dimdate`, and `star.factinternetsales`. PostgreSQL stores these in a separate `star` schema inside the configured AdventureWorks database; SQLite stores them in `sqlite/star.sqlite3`, attached as `star`. They can be queried through SQL practice once initialized.

- **Full:** delete all managed star rows and rebuild from all online orders and their detail lines. Full loads capture source deletions and reconstruct explicitly recorded customer moves and scenario sale costs. Observation-only customer history is reset to the source's current snapshot. Existing surrogate IDs are not promised to survive a rebuild.
- **Partial:** upsert internet order lines using `(order_id, line_number)` as the unique business key. Optionally filter by an inclusive order-date range. With no range, reconcile all source lines. Dimensions refresh on every run, even for an empty date range. Reruns preserve fact IDs and do not create duplicate sales. The result's `updated` count means existing source lines processed, including unchanged lines.
- **Truncate:** empty all five managed star tables in one transaction, retaining table definitions and all source rows. The UI requires the truncate checkbox and CLI requires `--yes`. A partial load after truncation can populate a selected date range; a full load restores the complete snapshot.

Dimensions use stable source IDs for product and territory keys, and `YYYYMMDD` date keys. The date dimension contains observed order dates. Missing territories use key 0. Each fact represents one internet order line; `line_number` is the source sales detail ID. `standard_cost` is unit cost, `line_total` is discounted revenue, and `net_profit` is revenue minus quantity times unit cost (gross profit before other expenses).

Customer moves made through the scenario controls use SCD Type 2 at the supplied business effective date, even when several moves and sales occur between loads. The recorded timeline reconstructs these versions on both full and partial loads. Other customer attributes use SCD Type 2 at observation time. The first version starts at `0001-01-01`; later detected name, email, or location changes close the old version and create a new one at the load's UTC timestamp. Intervals are start-inclusive and end-exclusive. Existing facts retain their original customer attribution unless a recorded scenario timeline supplies authoritative dated attribution. New lines select the version valid on their order timestamp. Product attributes use SCD Type 1. Scenario sale costs are captured when each sale is recorded and survive full rebuilds. Other unit costs come from dated product cost history where available, falling back to current standard cost when unavailable; partial reloads retain each existing fact's stored unit cost.

The OLTP snapshot cannot reconstruct unobserved historical customer moves or missing historical costs. A backdated order uses the customer version known for that date. Partial loads use order dates, not modified timestamps or a saved watermark: they do not capture hard deletes, and corrections outside the selected range need a wider range or full reconciliation. Full rebuilding cannot preserve observation-only customer history; explicitly recorded move history is preserved in source-side tables. These limits are visible in the UI so a full rebuild is an intentional choice.

## Test the California → Texas scenario

Follow the four-step workspace on either backend:

1. In **Create customers**, create one customer with California selected. Their name appears in the shared **Customer** selector automatically.
2. Choose **Record a sale**. Select a mountain bike by name; the current unit price and cost appear above the form. Expand **Change this product’s price and cost for the next sale** and save cost 60 and price 100.
3. Record a February 1, 2026 sale with quantity 2 and discount 10%. Revenue is 180; cost is 120; gross profit is 60. The default first sale date is February 1 of the current year, and you can edit it.
4. Choose **Move customer**. The current home and latest sale date appear above the form. Select Texas, choose July 1, 2026, and fill the new address. State/country codes are supplied automatically and the city/postal fields start with an existing address for that state. Set Austin and 78701 for this example.
5. Return to **Record a sale**. The next sale date now defaults to August 1 (or the move date when later). Select the same bike, save cost 70 and list price 120, then record an August 1 sale with quantity 2 and discount 20%. Revenue is 192; cost is 140; gross profit is 52.
6. Choose **Load & compare**, select Partial or Full, and click **Load and show report**. Q1 remains California and Q3 is Texas. The report appears immediately with revenue/profit totals and detail by state, territory, quarter and product category. Partial date filters appear only when **Load a specific date range** is enabled.

**Advanced controls** under Load & compare contains the report SQL and confirmed star-table truncation. **Last action details** contains raw operation results when needed. Loading and truncating remain available before creating any fake customers; a customer selection is required only for sales, moves and the customer comparison report.

You can load between steps, or load once at the end. A full rebuild or star truncation followed by loading reconstructs this scenario from the source history. Repeating a load does not duplicate sales. Source sales use the address version valid on the selected order date; a late-entered Q1 sale still uses California. Moves are chronological and must occur after all that customer's existing sales (a move date is midnight/start-inclusive, so a sale on the move date belongs to the new state). Moves on a date already containing a sale must be recorded before that sale. Use different dates for multiple moves.

Product pricing updates set **current** `production.product.standardcost` and `listprice`; they do not backdate cost-history records. Each newly recorded scenario sale captures the current cost at entry time, even for a backdated sale. Its actual price and fractional discount are stored in the original order line, and its cost snapshot is stored in `sales.scenariosalecost`. Do pricing changes before recording the intended sale. Scenario address snapshots include the customer's name/email at capture; manual changes outside the scenario controls are not a complete CDC feed.

California and Texas can belong to the same AdventureWorks sales territory. The report displays customer home state separately from the credited territory so a customer move is visible even when the territory does not change.

`migrations/002_customer_scenarios.sql` defines the two source-side helper tables (`sales.customeraddresshistory`, `sales.scenariosalecost`) using portable DDL applied automatically on first use. Star truncation never clears them. Existing source data is not backfilled with invented move histories. These tables are included in future source exports, so those exports may have more than the original 69 tables. An old SQLite snapshot exported before this feature has no scenario history.

## Reset AdventureWorks to the original dataset

Open **Week 2 → Data management**, choose PostgreSQL or SQLite, then choose the **Reset AdventureWorks** section. Confirm **Delete my test data and restore original AdventureWorks**, then click the reset button for that backend. You can reach this section even when a source table has been deleted and the customer/product list cannot load.

Reset restores the original **69 source tables and 759,240 rows**. It removes fake customers/orders, moves and scenario history, product edits, custom tables/columns inside the AdventureWorks source schemas, and clears the derived star schema. The other backend is unchanged. After reset, create fresh scenarios or run a star load; the loader recreates the star tables as needed.

The operation uses the fixed archives in `assets/reset/`, not current SQLite files or live PostgreSQL data. These assets must be included in deployments (about 50 MB total); neither Docker nor PostgreSQL CLI tools are needed at runtime. Archive checksums are verified before changes start, all restored table counts are checked before committing, and failure rolls back the reset. SQLite restores original logical data/schema rather than byte-identical file layout, so the original export's physical file hashes need not match after a reset. PostgreSQL also rebuilds the convenience views and original public domains; dependent objects can be removed by CASCADE. It needs permissions to recreate these objects and create required extensions when absent.

This is an explicit destructive action with no undo button. For a reversible experiment, run against a disposable database/copy. No reset runs automatically when the app starts or is upgraded. Do not export the SQLite snapshot while a reset is running. Reset clears this browser session's cached choices and reports for that backend; other open browser sessions should refresh afterward.

```sh
# Confirmation is required; these commands remove changes in the selected database.
uv run python scripts/manage_data.py --backend sqlite reset --yes
uv run python scripts/manage_data.py --backend postgres reset --yes
# Reset a disposable SQLite copy:
uv run python scripts/manage_data.py --backend sqlite --directory /tmp/aw-copy reset --yes
```

## CLI

```sh
uv run python scripts/manage_data.py --backend sqlite fake --count 20 --seed 42 --order-date 2026-12-07
uv run python scripts/manage_data.py --backend sqlite fake --count 1 --customers-only --state-code CA
# Replace 12345 with the returned customer ID:
uv run python scripts/manage_data.py --backend sqlite pricing --product-id 771 --standard-cost 60 --list-price 100
uv run python scripts/manage_data.py --backend sqlite sale --customer-id 12345 --product-id 771 --order-date 2026-02-01 --quantity 2 --discount 0.1
uv run python scripts/manage_data.py --backend sqlite move --customer-id 12345 --effective-date 2026-07-01 --state-code TX --city Austin --address-line '100 Example Street' --postal-code 78701
uv run python scripts/manage_data.py --backend sqlite pricing --product-id 771 --standard-cost 70 --list-price 120
uv run python scripts/manage_data.py --backend sqlite sale --customer-id 12345 --product-id 771 --order-date 2026-08-01 --quantity 2 --discount 0.2
uv run python scripts/manage_data.py --backend sqlite load --mode full
uv run python scripts/manage_data.py --backend sqlite load --mode partial --start-date 2026-12-01 --end-date 2026-12-31
uv run python scripts/manage_data.py --backend sqlite truncate --yes
# Same commands support PostgreSQL:
uv run python scripts/manage_data.py --backend postgres load --mode partial
# Use a disposable copy of the SQLite files:
uv run python scripts/manage_data.py --backend sqlite --directory /tmp/aw-copy load --mode full
```

PostgreSQL uses existing `.env`/Streamlit connection settings with a dedicated write connection. The role needs source INSERT and sequence privileges for generation and CREATE/schema/table privileges for the star schema. Management operations serialize with a transaction advisory lock; generation also locks affected source tables to allocate explicit IDs safely and advances their serial sequences. Star extraction takes shared locks on its source tables for a consistent snapshot. PostgreSQL sequences can advance even if a subsequent transaction fails; gaps are expected.

SQLite operations use a file-backed coordinator, rollback journals, `BEGIN IMMEDIATE`, and attached source/star files for atomic commits across files. SQLite permits only one writer at a time; management requires writable local storage. Hosted ephemeral storage will lose changes on restart or redeploy. Avoid exporting snapshots during management operations. Generated star/coordinator files are ignored by Git.

## Verification

```sh
DB_BACKEND=sqlite uv run python -m unittest discover -s tests -v
# Requires a running PostgreSQL instance, pg_dump/pg_restore on PATH, and CREATEDB privileges.
# Only disposable databases named aw_pipeline_test_* are changed by these integration tests.
AW_TEST_POSTGRES=1 uv run python -m unittest discover -s tests -p test_data_pipeline.py -v
```
