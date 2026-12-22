from collections import Counter
from datetime import date

import pytest

from src.generator import (
    TRADE_MANDATORY, SETTLEMENT_MANDATORY, generate, next_business_day, write_dataset,
)
from src.loader import load_all


@pytest.fixture(scope="module")
def data():
    return generate(trade_count=3000, seed=7, errors_per_rule=50)


def test_same_seed_gives_identical_files(tmp_path):
    for folder, seed in [("a", 1), ("b", 1), ("c", 2)]:
        write_dataset(generate(500, seed, 10), tmp_path / folder)

    def read(folder):
        return {path.name: path.read_bytes() for path in (tmp_path / folder).iterdir()}

    assert read("a") == read("b")
    assert read("a") != read("c")


def test_row_count_and_errors_per_rule(data):
    assert len(data.trades) == 3000
    assert Counter(rule_id for rule_id, _, _ in data.planted) == {f"R{n:02d}": 50 for n in range(1, 11)}


def test_no_row_has_two_planted_errors(data):
    rows = [(table, row_id) for _, table, row_id in data.planted]
    assert len(rows) == len(set(rows))


def test_every_mandatory_field_is_blanked_at_least_once(data):
    r03 = {(table, row_id) for rule, table, row_id in data.planted if rule == "R03"}
    trades = [t for t in data.trades if ("stg_trades", t.row_id) in r03]
    settlements = [s for s in data.settlements if ("stg_settlements", s.row_id) in r03]
    for name in TRADE_MANDATORY:
        assert any(getattr(t, name) is None for t in trades), name
    for name in SETTLEMENT_MANDATORY:
        assert any(getattr(s, name) is None for s in settlements), name


def test_too_few_trades_gives_a_clear_error():
    with pytest.raises(ValueError, match="at least 800 trades"):
        generate(trade_count=799, errors_per_rule=50)
    assert len(generate(trade_count=800, errors_per_rule=50).trades) == 800


def test_next_business_day():
    assert next_business_day(date(2025, 10, 10)) == date(2025, 10, 13)   # weekend
    assert next_business_day(date(2025, 11, 26)) == date(2025, 11, 28)   # Thanksgiving
    assert next_business_day(date(2025, 12, 31)) == date(2026, 1, 2)     # New Year


def test_loader_keeps_nulls_and_exact_amounts(conn, data, tmp_path):
    write_dataset(data, tmp_path)
    counts = load_all(conn, tmp_path)
    assert counts["stg_trades"] == 3000
    assert counts["stg_settlements"] == len(data.settlements)

    in_file = {s.row_id: s.settled_amount for s in data.settlements}
    in_database = dict(conn.execute("SELECT row_id, settled_amount FROM stg_settlements"))
    assert in_database == in_file


def test_loading_twice_does_not_double_the_rows(conn, data, tmp_path):
    write_dataset(data, tmp_path)
    load_all(conn, tmp_path)
    load_all(conn, tmp_path)
    assert conn.execute("SELECT COUNT(*) FROM stg_trades").fetchone() == (3000,)


def test_failed_load_keeps_the_old_data(conn, data, tmp_path):
    write_dataset(data, tmp_path)
    load_all(conn, tmp_path)
    (tmp_path / "stg_settlements.csv").write_text("wrong,header\n1,2\n")
    with pytest.raises(Exception, match="header"):
        load_all(conn, tmp_path)
    assert conn.execute("SELECT COUNT(*) FROM stg_trades").fetchone() == (3000,)
