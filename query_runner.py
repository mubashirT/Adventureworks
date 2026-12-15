"""Execute one results query per click using the existing local .env settings."""
from dataclasses import dataclass
import os
import sqlite3
import re
import tomllib
from contextlib import closing
from pathlib import Path
from time import perf_counter

from dotenv import dotenv_values
import pandas as pd
import psycopg

ROOT = Path(__file__).resolve().parent
MAX_ROWS = 1_000
SCHEMAS = ("person", "humanresources", "production", "purchasing", "sales", "dbo")


def app_settings():
    secrets_file = ROOT / ".streamlit/secrets.toml"
    secrets = tomllib.loads(secrets_file.read_text()) if secrets_file.exists() else {}
    return {**dotenv_values(ROOT / ".env"), **secrets, **os.environ}


def database_backend():
    settings = app_settings()
    backend = settings.get("DB_BACKEND", "postgres" if settings.get("POSTGRES_PASSWORD") else "sqlite")
    if backend not in ("postgres", "sqlite"):
        raise ValueError("DB_BACKEND must be postgres or sqlite.")
    return backend


def open_sqlite(directory=None, *, restrict=None):
    directory = Path(directory or ROOT / "sqlite").resolve()
    connection = sqlite3.connect(":memory:", uri=True)
    connection.create_function("regexp", 2, lambda pattern, text: int(re.search(pattern, text or "") is not None), deterministic=True)
    try:
        for schema in SCHEMAS:
            path = directory / f"{schema}.sqlite3"
            if not path.is_file():
                raise ValueError("SQLite data is missing. Run uv run python scripts/export_sqlite.py locally and include sqlite/ when deploying.")
            connection.execute(f'ATTACH DATABASE ? AS "{schema}"', (path.as_uri() + "?mode=ro",))
        star = directory / 'star.sqlite3'
        if star.is_file():
            connection.execute('ATTACH DATABASE ? AS star', (star.as_uri() + '?mode=ro',))
        connection.execute("PRAGMA query_only = ON")
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

        def authorize(action, arg1, arg2, database, trigger):
            if action not in allowed or (action == sqlite3.SQLITE_FUNCTION and arg2 == "load_extension"):
                return sqlite3.SQLITE_DENY
            if restrict is not None and not restrict(action, arg1, arg2, database):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)
        return connection
    except Exception:
        connection.close()
        raise


@dataclass
class QueryResult:
    data: pd.DataFrame
    elapsed: float
    truncated: bool


def connection_settings():
    settings = app_settings()
    password = settings.get("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("Set POSTGRES_PASSWORD in .env, or run bash scripts/setup.sh first.")
    return {
        "host": settings.get("POSTGRES_HOST", "127.0.0.1"),
        "port": int(settings.get("POSTGRES_PORT", "5433")),
        "dbname": settings.get("POSTGRES_DB", "adventureworks"),
        "user": settings.get("POSTGRES_USER", "postgres"),
        "password": password,
        "connect_timeout": 5,
        "application_name": "adventureworks-streamlit",
        "options": "-c statement_timeout=30000 -c default_transaction_read_only=on",
    }


def unique_names(names):
    """Arrow tables need distinct labels, including for SELECT * across joins."""
    used, result = set(), []
    for name in names:
        candidate, suffix = name, 2
        while candidate in used:
            candidate = f"{name}_{suffix}"
            suffix += 1
        used.add(candidate)
        result.append(candidate)
    return result


def run_query(sql, *, backend=None):
    if not sql.strip():
        raise ValueError("Enter a SQL query before running it.")
    backend = database_backend() if backend is None else backend
    if backend not in ("postgres", "sqlite"):
        raise ValueError("DB_BACKEND must be postgres or sqlite.")
    start = perf_counter()
    if backend == "sqlite":
        with closing(open_sqlite()) as connection:
            connection.set_progress_handler(lambda: int(perf_counter() - start > 30), 1000)
            cursor = connection.execute(sql)
            if cursor.description is None:
                raise ValueError("Use a query that returns rows, such as SELECT or WITH.")
            columns = unique_names(col[0] for col in cursor.description)
            rows = cursor.fetchmany(MAX_ROWS + 1)
        return QueryResult(pd.DataFrame(rows[:MAX_ROWS], columns=columns), perf_counter() - start, len(rows) > MAX_ROWS)
    with psycopg.connect(**connection_settings()) as connection:
        connection.read_only = True
        with connection.cursor() as cursor:
            # Extended-query preparation rejects multiple statements in one run.
            cursor.execute(sql, prepare=True)
            if cursor.description is None:
                raise ValueError("Use a query that returns rows, such as SELECT or WITH.")
            columns = unique_names(col.name for col in cursor.description)
            rows = cursor.fetchmany(MAX_ROWS + 1)
    return QueryResult(
        data=pd.DataFrame(rows[:MAX_ROWS], columns=columns),
        elapsed=perf_counter() - start,
        truncated=len(rows) > MAX_ROWS,
    )
