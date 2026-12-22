import pytest

from src import engine
from src.db import ROOT
from src.evaluate import evaluate
from src.generator import HOLIDAYS, generate, write_dataset
from src.loader import load_all
from tests.helpers import add_settlement, add_trade


def run(conn):
    run_id = engine.start_run(conn)
    engine.execute_run(conn, run_id)
    return run_id


def plant(conn, rule_id, table_name, row_id):
    conn.execute("INSERT INTO planted_errors VALUES (%s, %s, %s)", [rule_id, table_name, row_id])


def test_run_saves_findings_and_status(conn):
    add_trade(conn)  # it has no settlement
    run_id = run(conn)
    assert conn.execute(
        "SELECT status, rows_checked, finished_at IS NOT NULL FROM check_runs WHERE run_id = %s", [run_id]
    ).fetchone() == ("COMPLETED", 1, True)
    rule_id, severity, trade_ref, evidence = conn.execute(
        "SELECT rule_id, severity, trade_ref, evidence FROM findings"
    ).fetchone()
    assert (rule_id, severity, trade_ref) == ("R05", "HIGH", "T1")
    assert evidence["gross_amount"] == "5000.00"  # text, so no float is involved


def test_failed_run_is_recorded_and_keeps_no_findings(conn, monkeypatch):
    add_trade(conn)
    conn.commit()
    checks = engine.load_checks()
    monkeypatch.setattr(engine, "load_checks", lambda: {"R05": checks["R05"], "R99": "SELECT broken"})
    run_id = engine.start_run(conn)
    with pytest.raises(Exception, match="broken"):
        engine.execute_run(conn, run_id)
    assert conn.execute("SELECT status FROM check_runs").fetchone() == ("FAILED",)
    assert conn.execute("SELECT COUNT(*) FROM findings").fetchone() == (0,)


def test_only_the_evaluation_uses_the_answer_key():
    allowed = {"schema.sql", "generator.py", "loader.py", "evaluate.py"}
    files = [*ROOT.glob("sql/**/*.sql"), *ROOT.glob("src/**/*.py")]
    users = {path.name for path in files if "planted_errors" in path.read_text(encoding="utf-8")}
    assert users == allowed


def test_evaluation_counts_each_kind_of_result(conn):
    add_trade(conn, row_id=1, trade_ref="T1")                           # planted and found by R05
    add_trade(conn, row_id=2, trade_ref="T2", affirmed_at=None)         # found by R05 and R09
    add_trade(conn, row_id=3, trade_ref="T3")                           # R05 finding, not planted
    add_trade(conn, row_id=4, trade_ref="T4", quantity=7)
    add_settlement(conn, row_id=4, trade_ref="T4", quantity=7)
    plant(conn, "R05", "stg_trades", 1)
    plant(conn, "R09", "stg_trades", 2)  # so the R05 finding on row 2 is a second finding
    plant(conn, "R07", "stg_trades", 4)  # nothing is wrong with row 4, so this is missed
    # Same details within 60 seconds would also trigger R02, so use separate times.
    conn.execute("UPDATE stg_trades SET executed_at = executed_at + row_id * INTERVAL '5 minutes'")

    report = evaluate(conn, run(conn))

    assert report["overall"] == {
        "planted": 3, "correct": 2, "missed": 1, "second": 1, "false_positives": 1,
        "precision": 0.5, "recall": 2 / 3,
    }
    assert report["second_findings"] == {("R05", "R09"): 1}
    assert report["missed"] == [("R07", "stg_trades", 4)]
    assert report["false_positives"] == [("R05", "stg_trades", 3)]


def test_full_pipeline(conn, tmp_path):
    data = generate(trade_count=5000, seed=11, errors_per_rule=20)
    write_dataset(data, tmp_path)
    load_all(conn, tmp_path)
    run_id = run(conn)
    report = evaluate(conn, run_id)

    # R10 is left out: small price errors and quiet days can be missed by design.
    for rule_id, result in report["rules"].items():
        if rule_id != "R10":
            assert result["recall"] == 1, rule_id
    assert report["false_positives"] == []

    flagged = {row_id for (row_id,) in conn.execute("SELECT row_id FROM findings WHERE table_name = 'stg_trades'")}
    for name, row_ids in data.tricky.items():
        assert len(row_ids) == 20
        assert flagged.isdisjoint(row_ids), name

    # The data must really contain trades just before a weekend and before a holiday.
    trade_dates = {trade.trade_date for trade in data.trades if trade.trade_date}
    assert any(day.weekday() == 4 for day in trade_dates)
    assert any((holiday - day).days == 1 for holiday in HOLIDAYS for day in trade_dates)
