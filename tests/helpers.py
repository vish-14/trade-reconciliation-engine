"""Small functions that keep the rule tests short."""

from psycopg import sql
from psycopg.rows import dict_row

from src.engine import PARAMETERS, load_checks

# A clean trade on Tuesday 7 October 2025, and its matching settlement.
TRADE = {
    "row_id": 1, "trade_ref": "T1", "account_id": "ACC1", "security_id": "SEC1",
    "side": "BUY", "quantity": 100, "price": "50.00", "gross_amount": "5000.00",
    "currency": "USD", "executed_at": "2025-10-07 10:00 America/New_York",
    "trade_date": "2025-10-07", "affirmed_at": "2025-10-07 12:00 America/New_York",
}
SETTLEMENT = {
    "row_id": 1, "settlement_ref": "S1", "trade_ref": "T1", "quantity": 100,
    "settled_amount": "5000.00", "settlement_date": "2025-10-08", "status": "SETTLED",
}


def insert(conn, table, row):
    conn.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(sql.Placeholder() * len(row)),
        ),
        list(row.values()),
    )


def add_trade(conn, **changes):
    insert(conn, "stg_trades", {**TRADE, **changes})


def add_settlement(conn, **changes):
    insert(conn, "stg_settlements", {**SETTLEMENT, **changes})


def run_rule(conn, rule_id):
    """Run one check and return its findings as dictionaries."""
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(load_checks()[rule_id], PARAMETERS).fetchall()


def flagged(conn, rule_id):
    """Run one check and return only the reported row_ids."""
    return sorted(finding["row_id"] for finding in run_rule(conn, rule_id))
