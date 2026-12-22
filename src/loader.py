"""Loads the CSV files into PostgreSQL with COPY.

Run:  python -m src.loader

This replaces everything in the database, including earlier runs and findings. A finding
points to a row_id, so it would be wrong once the staging rows have changed.
"""

from pathlib import Path

from psycopg import sql

from src.db import get_connection
from src.generator import DATA_DIR

TABLES = ["accounts", "securities", "market_holidays", "stg_trades", "stg_settlements", "planted_errors"]


def load_all(conn, folder=DATA_DIR):
    """Load every file in one transaction. If one file fails, nothing changes."""
    counts = {}
    with conn.transaction():
        conn.execute(
            "TRUNCATE accounts, securities, market_holidays, stg_trades, stg_settlements, "
            "planted_errors, findings, check_runs RESTART IDENTITY"
        )
        for table in TABLES:
            counts[table] = copy_file(conn, table, Path(folder) / f"{table}.csv")
    conn.commit()

    # ANALYZE updates the statistics used to choose a query plan. VACUUM lets PostgreSQL
    # answer R02 from its index alone. VACUUM cannot run inside a transaction.
    conn.autocommit = True
    conn.execute("VACUUM ANALYZE")
    conn.autocommit = False
    return counts


def copy_file(conn, table, path):
    # HEADER MATCH makes PostgreSQL reject a file whose columns are not in table order.
    command = sql.SQL("COPY {} FROM STDIN WITH (FORMAT csv, HEADER MATCH)").format(sql.Identifier(table))
    with conn.cursor() as cur, open(path, "rb") as file:
        with cur.copy(command) as copy:
            while chunk := file.read(1024 * 1024):
                copy.write(chunk)
        return cur.rowcount


def main():
    with get_connection() as conn:
        for table, count in load_all(conn).items():
            print(f"{table:<16} {count:>9,} rows")


if __name__ == "__main__":
    main()
