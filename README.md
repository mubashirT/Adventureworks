# AdventureWorks PostgreSQL

AdventureWorks OLTP imported from the supplied Microsoft install files into a dedicated PostgreSQL 17 Docker container on OrbStack.

## Quick start

Requirements:

- Python 3.
- Docker with Docker Compose and a running engine. The scripts default to the `orbstack` context.
- The extracted AdventureWorks OLTP install directory containing `instawdb.sql` and all 69 CSV files. Source data is supplied separately and is not committed to this repository.
- Graphviz (`dot`) only if you want to regenerate the schema diagrams.

From the repository root, prepare the data, start PostgreSQL, import into an empty database, and verify:

```sh
bash scripts/setup.sh "$HOME/Downloads/AdventureWorks-oltp-install-script"
```

Pass a different source directory as the first argument if needed. Setup creates `.env` with a random password when the file does not exist, starts the container, and saves the import output to `import.log`.

To use another Docker engine, find its context and pass it to setup:

```sh
docker context ls
DOCKER_CONTEXT=your-context bash scripts/setup.sh /path/to/AdventureWorks-oltp-install-script
```

Replace `orbstack` in the management commands below with that context too.

## Connect

| Connection setting | Value |
| --- | --- |
| Host | `127.0.0.1` |
| Port | `5433` |
| Database | `adventureworks` |
| Username | `postgres` |
| Password | `POSTGRES_PASSWORD` in [.env](.env) |
| Container | `adventureworks-postgres` |
| Persistent volume | `adventureworks_postgres_data` |

Open a SQL shell:

```sh
docker --context orbstack compose exec postgres psql -U postgres -d adventureworks
```

Example SQL:

```sql
SELECT productid, name, listprice FROM production.product LIMIT 10;
SELECT count(*) FROM sales.salesorderheader;
```

Use the same connection settings in pgAdmin, DBeaver, or another PostgreSQL client. The port is bound to localhost. To customize the initial password or host port, copy `.env.example` to `.env` and edit it before running setup. Changing `.env` after initialization does not change the database role's password.

## Streamlit SQL practice

The sidebar lists section links directly beneath **Week 1: Foundations** and **Week 2: Dimensional Modeling**, with the current section highlighted. Each reading topic has its own page and URL. **Next** and **Previous** buttons at the bottom move through the sections in course order, including between weeks. Week 1 also has SQL practice containing the existing Basic, Intermediate, Business, and Examples tabs; it remains the default landing page. Reading content lives in `reading.py`; its `##` headings define the section pages, which do not require a database connection.

The practice page groups hardcoded questions into tabs. Select a question, edit its SQL, and click **Run query** to display the result on the page. The Ace editor provides SQL syntax highlighting, line numbers, indentation, and autocomplete as you type (or press **Ctrl+Space**). **Format SQL** indents the query and uppercases SQL keywords without executing it. Suggestions cover SQL keywords and words in the editor, rather than live database schema lookups. Editing alone does not execute SQL. Drafts and results stay with their question and database backend during the browser session; UI edits do not modify source files. Switching backends loads that backend's draft or matching solution instead of carrying over another dialect's SQL.

The **Basic SQL: select, join, group by** tab contains the 20 read-only exercises (including lettered parts) from question set 1 in the supplied *AdventureWorks SQL Questions and Output Document 1.3.pdf*. Question wording and hints are included. Editable solutions are included for every question. The original working example is kept under **Examples**.

The basic exercises use 2023 and 2024, two complete years within the imported sales data (2022-05-30 through 2025-06-29). Dates have been updated in both the questions and their SQL solutions. Table-creation, update, and delete exercises 19a-25 have been removed from the first set.

The **Intermediate SQL: CTEs Window functions** tab contains six easy exercises: customer spending with a CTE, product price ranks, previous order amounts with LAG, product stock with a CTE, running vacation hours, and customer average order amounts. Each uses one main concept and at most two tables. Matching editable solutions are included.

The **business questions** tab contains eight easy questions: discounted versus full-price sales, top customers, repeat customers, salesperson totals, vendor order counts, online versus reseller sales, monthly sales, and scrap quantities by reason. Most use a single table; the others use one join. Prompts and expected columns match the simplified solutions.

All 14 exercises in these two tabs use the available dataset without historical-year restrictions. The basic set remains unchanged. Existing intermediate/business editors load the revised answer once and clear stale results; subsequent user edits remain editable.
With the PostgreSQL container running, install the Python dependencies and start the page:

```sh
uv sync
uv run streamlit run app.py --server.address 127.0.0.1
```

Open [http://localhost:8501](http://localhost:8501). The Python environment uses Python 3.13, with dependencies recorded in `pyproject.toml` and pinned in `uv.lock`. The application reads the existing `.env` password and port. Optional environment variables `POSTGRES_HOST`, `POSTGRES_DB`, and `POSTGRES_USER` override the local defaults; environment variables take precedence over `.env`.

The **Dashboards** sidebar section includes **Sales dashboard** for sales, orders, unique customers, and average order value, with year and channel filters, monthly trends, and sales by product category and territory. **SQL practice dashboards** visualizes four exercises covering December 2023 subtotals, category and territory sales, top customers, and sales channels. Each exercise includes its original question, SQL for the active database, and result table.

Open **AI data chat** in the same section to ask questions and generate charts or tables. Enter an OpenRouter API key in the page's password field, or set `OPENROUTER_API_KEY` in your local `.env` or Streamlit secrets. The chat uses `openrouter/free`, which routes requests to available free models with tool support.

The chat inspects the reporting schema and runs read-only SQL against the bundled SQLite sales, production, and purchasing data, even when other pages use PostgreSQL. OpenRouter receives chat messages, schema details, and a small preview of query results. The app renders tables and charts locally and shows the SQL it ran. If the model returns no summary after running queries, the chat automatically retries the summary up to twice using the existing results, without rerunning SQL. If a summary is still unavailable, the query results remain visible.

The 34 supplied exercises have tested PostgreSQL and SQLite solutions in `solutions.py`. The app chooses the correct dialect automatically. Use **Restore solution** to reload an answer after editing. See [solution conventions](docs/sql-solutions.md) for interpretation choices.

Add new exercises to the appropriate tuple in `questions.py`:

```python
Question(
    id="unique-question-id",
    title="Count products",
    question="How many products are in the product table?",
    sql="SELECT count(*) AS products FROM production.product;",
),
```

Each question and question set needs a unique ID. `BASIC_SQL_QUESTIONS` contains set 1; `QUESTION_SETS` defines the tabs. Questions are displayed as fixed text; their starting queries are editable in the page. Results show the executed SQL, elapsed time, and up to 1,000 rows; database errors appear on the page. Runs accept a single statement, use a read-only transaction, and time out after 30 seconds. Queries run fresh on each click, without result caching.

Run the checks, including the editable-query flow against the local database:

```sh
uv run python -m unittest discover -s tests -v
RUN_DB_TESTS=1 uv run python -m unittest discover -s tests -v
```

## Database contents

### SQLite and hosting

The app supports PostgreSQL locally and SQLite when hosted. The bundled `sqlite/` directory contains all 69 base tables and 759,240 rows, verified against PostgreSQL. No Docker is needed on Streamlit Community Cloud. See [deployment instructions](docs/streamlit-deployment.md) and [snapshot details](sqlite/README.md).

Local `.env` credentials select PostgreSQL by default. Without PostgreSQL credentials, the default is SQLite. Set `DB_BACKEND=postgres` or `DB_BACKEND=sqlite` explicitly in environment variables or Streamlit secrets. The UI shows the selected database and exercise-specific compatibility notes in SQLite mode. CTEs and window functions work on both; SQL dialects and numeric precision differ. PostgreSQL views and server behavior are not exported.

To refresh the snapshot from Docker: `uv run python scripts/export_sqlite.py`. Include the resulting schema files and `manifest.json` in GitHub when deploying. The snapshot is read-only; it is not persistent storage for hosted user edits.

The supplied dataset contains **69 tables and 759,240 rows**, including 19,972 people, 504 products, 31,465 sales orders, and 121,317 sales order lines.

| Schema | Tables | Contents |
| --- | ---: | --- |
| `person` | 13 | People, addresses, and contact information |
| `humanresources` | 6 | Employees, departments, and pay history |
| `production` | 25 | Products, inventory, documents, and manufacturing |
| `purchasing` | 5 | Vendors and purchase orders |
| `sales` | 19 | Customers, sales orders, territories, and offers |
| `dbo` | 1 | Source database build information |

The database also includes 87 regular views, two materialized views, and 90 validated foreign keys. The original source directory is left unchanged. Credentials, converted data, and import logs are excluded from Git.

## Schema diagrams

- [Complete diagram: all tables and foreign keys](docs/schema/complete.svg).
- [Detailed diagrams by schema, including every column](docs/schema/README.md).
- [Editable Mermaid source](docs/schema/complete.mmd).

Regenerate the diagrams from the running database:

```sh
python3 scripts/diagram.py --context orbstack
```

## Manage the container

Run these commands from the repository root:

```sh
# Check container health and port mapping.
docker --context orbstack compose ps

# Stop or start; both retain the data.
docker --context orbstack compose stop
docker --context orbstack compose up -d --wait

# Inspect PostgreSQL logs.
docker --context orbstack compose logs --tail=100 postgres

# Verify all source row counts, binary checksums, review text, and views.
docker --context orbstack compose exec -T -w /import postgres \
  psql -X -U postgres -d adventureworks -v ON_ERROR_STOP=1 -f verify.sql
```

The setup script checks an existing database instead of reimporting over it. The initial import uses a single transaction and stops on the first error. `import.log` contains the import output, and `data/manifest.json` records source SHA-256 hashes and expected row counts for every supplied CSV file. Avoid `docker compose down -v` unless you intend to delete this database's persistent data.

## Data generation and star-schema loads

Open **Week 2: Dimensional Modeling → Data management** to generate Faker customers and internet orders in
AdventureWorks, run full or partial star-schema loads, and truncate the star tables.
Both PostgreSQL and SQLite are supported. Partial loads optionally select an inclusive
order-date range and upsert sales without duplicates. See [data management](docs/data-management.md)
for CLI commands, storage details, and the limits of observed customer history. You can also
create customers without orders, record repeat sales, set dated address moves, and update
product costs/prices to test the California-to-Texas scenario. Recorded move history and
scenario sale costs survive full star rebuilds; a built-in history report compares regions and margins.

The **Reset AdventureWorks** section restores the selected PostgreSQL or SQLite source
to the original 69 tables and 759,240 rows, removes test/schema changes, and clears the
star schema after explicit confirmation. Include `assets/reset/` when deploying.

## Project layout

```text
compose.yaml          PostgreSQL service, health check, port, and persistent volume
.env.example          Example connection configuration
app.py                Streamlit question, SQL editor, Run button, and results
questions.py          Hardcoded questions with populated SQL defaults
solutions.py          PostgreSQL and SQLite solutions for all 34 exercises
query_runner.py       PostgreSQL query execution and result preview
data_management.py    Streamlit source generation and star load controls
data_pipeline.py      Shared PostgreSQL and SQLite management operations
pyproject.toml        Python application dependencies
uv.lock               Reproducible Python dependency versions
tests/                UI and live database checks
scripts/setup.sh      Prepare, start, import, and verify
scripts/prepare.py    Convert source files and generate import/verification SQL
scripts/diagram.py    Generate diagrams from PostgreSQL catalog metadata
scripts/manage_data.py CLI for fake data, full/partial loads, and star truncation
docs/schema/          Schema diagrams, editable sources, and catalog metadata
vendor/               Upstream PostgreSQL schema, license, and provenance
data/                 Generated data, manifest, and SQL; ignored by Git
```

## PostgreSQL conversion

The supplied `instawdb.sql` is a SQL Server installer. The PostgreSQL schema is adapted from [Lorin Thwaits' AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres); the upstream SQL and MIT license are retained in `vendor/`. [vendor/PROVENANCE.md](vendor/PROVENANCE.md) records the downloaded file's hash.

`scripts/prepare.py` reads the source file delimiters and writes PostgreSQL-compatible files into `data/`. It preserves UTF-8, XML, multiline text, photo/document bytes, and serialized spatial bytes. Hierarchy IDs become paths through the port's conversion routines. SQL Server's NUL hierarchy root becomes `00` before conversion, and NUL-only file extensions become empty values. Spatial data remains `bytea`, without PostGIS conversion.

Local adjustments retain source computed-column values as ordinary snapshot columns, import the supplied reviews rather than upstream hardcoded older reviews, include `dbo.awbuildversion`, retain UTF-8 throughout, and advance serial sequences after importing explicit IDs. SQL Server stored procedures, triggers, and automatic computed-column behavior are not recreated. The port includes 87 regular views and two materialized views; its historical fiscal-year pivot uses fixed years. Materialized views require a refresh after related data changes.

All 90 imported foreign keys are validated. Verification compares all 69 table row counts, binary checksums for spatial/photo/document data, review text, and execution of every imported view.
