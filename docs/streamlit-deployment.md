# Deploy on Streamlit Community Cloud

The repository supports PostgreSQL for local development and a bundled SQLite snapshot for hosting. Community Cloud does not need access to the local Docker container.

## Local PostgreSQL

Keep the existing `.env` with `POSTGRES_PASSWORD`. The default backend is PostgreSQL when that password exists. Set `DB_BACKEND=postgres` to select it explicitly. Start the container and app as documented in the root README.

## Preview the hosted configuration locally

```sh
DB_BACKEND=sqlite uv run streamlit run app.py --server.address 127.0.0.1 --server.port 8502
```

Open port 8502. The caption should read **Database: SQLite**. Queries should use SQLite syntax; the same schema-qualified table names work. The existing local app on port 8501 can continue using PostgreSQL.

## Deploy

1. Push this repository to a GitHub repository you control. Include `app.py`, `reading.py`, `questions.py`, `query_runner.py`, `sql_compatibility.py`, `solutions.py`, `pyproject.toml`, `uv.lock`, `requirements.txt`, `.streamlit/config.toml`, `assets/`, and **all files in `sqlite/`**. Keep `.env`, `.venv/`, and `.streamlit/secrets.toml` out of Git. The raw Microsoft CSV files under ignored `data/` are not needed for hosting.
2. In [Streamlit Community Cloud](https://share.streamlit.io/), create an app, select your GitHub repository and branch, and set the entrypoint to **`app.py`**. Choose **Python 3.13** in Advanced settings.
3. Set the following in the app's Advanced settings / Secrets, then deploy:

```toml
DB_BACKEND = "sqlite"
```

No database password is needed in the hosted app. With no PostgreSQL password configured, it defaults to SQLite even without this secret. An explicit `DB_BACKEND` is recommended for predictable configuration. Backend settings load from `.env`, then Streamlit's `.streamlit/secrets.toml`, then environment variables, with later sources taking precedence.

The committed Streamlit config does not pin an address or port; Community Cloud controls its listener. For local-only binding, use `--server.address 127.0.0.1`.

## Data and SQL behavior

- This is a bundled read-only dataset, so app restarts can reload the same snapshot from GitHub. Hosted filesystem changes are not durable; do not use this arrangement to persist users' answers or database writes. SQL drafts/results remain session state.
- PostgreSQL-specific SQL is not automatically portable to SQLite. Dates, casts, regular expressions, XML operations, and exact decimal arithmetic differ. See [SQLite snapshot details](../sqlite/README.md).
- PostgreSQL views and server-side objects are not included. All exercise base tables are included. To refresh data, export locally and commit the new snapshot files.
- The hosted app keeps the existing 1,000-row display limit and 30-second query timeout.

Official references: [deploying an app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [including local files](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/file-organization), and [local file persistence limitations](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data).

## Data management storage

**Week 2: Dimensional Modeling → Data management** supports Faker source inserts and star-schema loads for
both backends. SQLite management needs a writable snapshot directory; generated source
and star data on ephemeral hosting can disappear on restart or redeploy. PostgreSQL
management uses the configured role with write and schema-creation privileges.
See [data management](data-management.md) for load semantics and CLI commands.
