"""Opens connections to PostgreSQL using the settings in .env."""

import os
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
SCHEMA_FILE = ROOT / "sql" / "schema.sql"


def load_env_file(path=ENV_FILE):
    """Copy KEY=value lines into the environment.

    Variables that are already set win, so CI can use its own values without a file.
    """
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


def get_connection(dbname=None, **options):
    """Return a new connection. Use it in a "with" block so it is always closed."""
    load_env_file()
    return psycopg.connect(
        host=os.environ["POSTGRES_HOST"],
        port=os.environ["POSTGRES_PORT"],
        dbname=dbname or os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=5,
        **options,
    )


def recreate_database(name):
    """Drop a database and build it again from schema.sql.

    Used only for the test and benchmark databases, never for the main one.
    """
    # CREATE DATABASE cannot run inside a transaction, so autocommit is needed.
    with get_connection("postgres", autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    with get_connection(name) as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))
