"""Each rule has a passing case, a failing case and at least one edge case."""

import pytest

from tests.helpers import add_settlement, add_trade, flagged, run_rule


# R01: duplicate trade_ref

def test_r01_passes_unique_references(conn):
    add_trade(conn, row_id=1, trade_ref="T1")
    add_trade(conn, row_id=2, trade_ref="T2")
    assert flagged(conn, "R01") == []


def test_r01_flags_only_the_later_copies(conn):
    for row_id in (1, 2, 3):
        add_trade(conn, row_id=row_id)
    assert flagged(conn, "R01") == [2, 3]


@pytest.mark.parametrize("empty", [None, "", "  "])
def test_r01_edge_missing_references_are_not_duplicates(conn, empty):
    add_trade(conn, row_id=1, trade_ref=empty)
    add_trade(conn, row_id=2, trade_ref=empty)
    assert flagged(conn, "R01") == []


# R02: possible double booking

def add_pair(conn, second_time, **changes):
    add_trade(conn, row_id=1, trade_ref="T1", executed_at="2025-10-07 14:00:00Z")
    add_trade(conn, row_id=2, trade_ref="T2", executed_at=f"2025-10-07 {second_time}Z", **changes)


def test_r02_passes_similar_trades_10_minutes_apart(conn):
    add_pair(conn, "14:10:00")
    assert flagged(conn, "R02") == []


def test_r02_flags_the_second_trade(conn):
    add_pair(conn, "14:00:30")
    assert flagged(conn, "R02") == [2]


@pytest.mark.parametrize("second_time, expected", [("14:01:00", [2]), ("14:01:01", [])])
def test_r02_edge_60_seconds_is_included_and_61_is_not(conn, second_time, expected):
    add_pair(conn, second_time)
    assert flagged(conn, "R02") == expected


def test_r02_edge_different_quantity_is_a_different_trade(conn):
    add_pair(conn, "14:00:30", quantity=200)
    assert flagged(conn, "R02") == []


def test_r02_edge_same_reference_belongs_to_r01(conn):
    add_trade(conn, row_id=1)
    add_trade(conn, row_id=2)
    assert flagged(conn, "R02") == []


# R03: missing mandatory field

def test_r03_passes_complete_rows(conn):
    add_trade(conn)
    add_settlement(conn)
    assert flagged(conn, "R03") == []


def test_r03_flags_a_trade_and_a_settlement(conn):
    add_trade(conn, row_id=5, price=None)
    add_settlement(conn, row_id=9, settlement_date=None)
    found = {(f["table_name"], f["row_id"]) for f in run_rule(conn, "R03")}
    assert found == {("stg_trades", 5), ("stg_settlements", 9)}


def test_r03_edge_two_missing_fields_give_one_finding(conn):
    add_trade(conn, side="  ", price=None)  # spaces count as missing
    [finding] = run_rule(conn, "R03")
    assert finding["evidence"] == {"missing_fields": ["side", "price"]}


def test_r03_edge_missing_affirmation_belongs_to_r09(conn):
    add_trade(conn, affirmed_at=None)
    assert flagged(conn, "R03") == []


# R04: unknown account or security

def test_r04_passes_known_account_and_security(conn):
    add_trade(conn)
    assert flagged(conn, "R04") == []


@pytest.mark.parametrize("change", [{"account_id": "NOPE"}, {"security_id": "NOPE"}])
def test_r04_flags_unknown_values(conn, change):
    add_trade(conn, **change)
    assert flagged(conn, "R04") == [1]


def test_r04_edge_both_unknown_give_one_finding(conn):
    add_trade(conn, account_id="X", security_id="Y")
    [finding] = run_rule(conn, "R04")
    assert finding["message"] == "Unknown account X; Unknown security Y"


def test_r04_edge_missing_account_belongs_to_r03(conn):
    add_trade(conn, account_id=None)
    assert flagged(conn, "R04") == []


# R05: trade with no settlement

def test_r05_passes_a_settled_trade(conn):
    add_trade(conn)
    add_settlement(conn)
    assert flagged(conn, "R05") == []


def test_r05_flags_a_trade_without_settlement(conn):
    add_trade(conn, row_id=1, trade_ref="T1")
    add_trade(conn, row_id=2, trade_ref="T2")
    add_settlement(conn, trade_ref="T1")
    assert flagged(conn, "R05") == [2]


def test_r05_edge_works_when_a_settlement_has_no_reference(conn):
    # With NOT IN instead of NOT EXISTS, this NULL would hide every finding.
    add_trade(conn)
    add_settlement(conn, trade_ref=None)
    assert flagged(conn, "R05") == [1]
