"""Runs every SQL check and saves the results in the findings table.

Run:  python -m src.engine
"""

from src import config
from src.db import ROOT, get_connection

CHECKS_DIR = ROOT / "sql" / "checks"

# Values that a check can use, written in SQL as %(name)s.
PARAMETERS = {
    "price_limit": config.PRICE_DEVIATION_LIMIT,
    "min_trades": config.MIN_TRADES_FOR_MEDIAN,
}


def load_checks():
    """Return {"R01": "SELECT ...", ...} from the files in sql/checks."""
    checks = {}
    for path in sorted(CHECKS_DIR.glob("R*.sql")):
        rule_id = path.name[:3]
        checks[rule_id] = path.read_text(encoding="utf-8").strip().rstrip(";")
    return checks


def start_run(conn):
    """Create the run row and commit it, so its status is visible straight away."""
    run_id = conn.execute("INSERT INTO check_runs DEFAULT VALUES RETURNING run_id").fetchone()[0]
    conn.commit()
    return run_id


def execute_run(conn, run_id):
    """Run all checks in one transaction. If one fails, no findings are kept."""
    try:
        for query in load_checks().values():
            conn.execute(
                f"""
                INSERT INTO findings
                    (run_id, rule_id, severity, table_name, row_id, trade_ref, message, evidence)
                SELECT %(run_id)s, rule_id, severity, table_name, row_id, trade_ref, message, evidence
                FROM ({query}
                ) AS result
                """,
                {**PARAMETERS, "run_id": run_id},
            )
        conn.execute(
            """
            UPDATE check_runs
            SET status = 'COMPLETED',
                finished_at = clock_timestamp(),
                rows_checked = (SELECT COUNT(*) FROM stg_trades) + (SELECT COUNT(*) FROM stg_settlements)
            WHERE run_id = %s
            """,
            [run_id],
        )
        conn.commit()
    except Exception:
        conn.rollback()
        conn.execute(
            "UPDATE check_runs SET status = 'FAILED', finished_at = clock_timestamp() WHERE run_id = %s",
            [run_id],
        )
        conn.commit()
        raise


def main():
    with get_connection() as conn:
        run_id = start_run(conn)
        execute_run(conn, run_id)
        rows, seconds = conn.execute(
            "SELECT rows_checked, EXTRACT(EPOCH FROM finished_at - started_at) FROM check_runs WHERE run_id = %s",
            [run_id],
        ).fetchone()
        print(f"Run {run_id}: checked {rows:,} rows in {seconds:.1f} seconds")
        for rule_id, count in conn.execute(
            "SELECT rule_id, COUNT(*) FROM findings WHERE run_id = %s GROUP BY rule_id ORDER BY rule_id",
            [run_id],
        ):
            print(f"  {rule_id}  {count:>6,}")


if __name__ == "__main__":
    main()
