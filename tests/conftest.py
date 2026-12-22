"""Shared test setup. Tests use their own database, so they never touch the main data."""

import os

import pytest

from src.db import get_connection, load_env_file, recreate_database

# Set TEST_DATABASE to run two sets of tests at the same time without a clash.
TEST_DATABASE = os.environ.get("TEST_DATABASE", "trade_quality_test")
TABLES = [
    "findings", "check_runs", "planted_errors", "stg_trades", "stg_settlements",
    "accounts", "securities", "market_holidays",
]

load_env_file()
os.environ["POSTGRES_DB"] = TEST_DATABASE


@pytest.fixture(scope="session", autouse=True)
def database():
    recreate_database(TEST_DATABASE)


@pytest.fixture
def conn():
    """A connection to an empty database with a little reference data."""
    with get_connection() as connection:
        for table in TABLES:
            connection.execute(f"DELETE FROM {table}")  # faster than TRUNCATE on tiny tables
        connection.execute("INSERT INTO accounts VALUES ('ACC1', 'Test Account')")
        connection.execute("INSERT INTO securities VALUES ('SEC1', 'SYN1', 'Test Company')")
        connection.execute("INSERT INTO market_holidays VALUES ('2025-11-27', 'Thanksgiving Day')")
        connection.commit()
        yield connection
