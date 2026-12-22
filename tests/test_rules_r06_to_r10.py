"""Each rule has a passing case, a failing case and at least one edge case."""

import pytest

from src import config
from tests.helpers import add_settlement, add_trade, flagged, run_rule


# R06: settlement with no trade

def test_r06_passes_a_matched_settlement(conn):
    add_trade(conn)
    add_settlement(conn)
    assert flagged(conn, "R06") == []


def test_r06_flags_a_settlement_without_trade(conn):
    add_trade(conn)
    add_settlement(conn, row_id=1)
    add_settlement(conn, row_id=2, trade_ref="UNKNOWN")
    assert flagged(conn, "R06") == [2]


def test_r06_edge_missing_reference_belongs_to_r03(conn):
    add_settlement(conn, trade_ref=None)
    assert flagged(conn, "R06") == []


# R07: quantity or amount mismatch

def test_r07_passes_equal_values(conn):
    add_trade(conn)
    add_settlement(conn)
    assert flagged(conn, "R07") == []


@pytest.mark.parametrize("change", [{"quantity": 99}, {"settled_amount": "4000.00"}])
def test_r07_flags_a_difference(conn, change):
    add_trade(conn)
    add_settlement(conn, **change)
    assert flagged(conn, "R07") == [1]


@pytest.mark.parametrize("amount, expected", [
    ("5000.009", []), ("5000.01", []), ("4999.99", []), ("5000.0101", [1]), ("5000.02", [1]),
])
def test_r07_edge_tolerance_is_exactly_one_cent(conn, amount, expected):
    add_trade(conn)
    add_settlement(conn, settled_amount=amount)
    assert flagged(conn, "R07") == expected


def test_r07_edge_two_partial_settlements_are_added_up(conn):
    add_trade(conn)
    add_settlement(conn, row_id=1, quantity=60, settled_amount="3000.00")
    add_settlement(conn, row_id=2, quantity=40, settled_amount="2000.00")
    assert flagged(conn, "R07") == []


# R08: settlement date is not T+1

def test_r08_passes_the_next_day(conn):
    add_trade(conn)
    add_settlement(conn)
    assert flagged(conn, "R08") == []


@pytest.mark.parametrize("wrong", ["2025-10-07", "2025-10-09"])
def test_r08_flags_too_early_and_too_late(conn, wrong):
    add_trade(conn)
    add_settlement(conn, settlement_date=wrong)
    assert flagged(conn, "R08") == [1]


@pytest.mark.parametrize("trade_date, settlement_date, expected", [
    ("2025-10-10", "2025-10-13", []),   # Friday to Monday
    ("2025-10-10", "2025-10-11", [1]),  # Friday to Saturday
    ("2025-11-26", "2025-11-28", []),   # skips Thanksgiving
    ("2025-11-26", "2025-11-27", [1]),  # settles on Thanksgiving
])
def test_r08_edge_weekends_and_holidays(conn, trade_date, settlement_date, expected):
    add_trade(conn, trade_date=trade_date)
    add_settlement(conn, settlement_date=settlement_date)
    assert flagged(conn, "R08") == expected


def test_r08_edge_duplicate_trade_gives_one_finding(conn):
    add_trade(conn, row_id=1)
    add_trade(conn, row_id=2)
    add_settlement(conn, settlement_date="2025-10-20")
    assert flagged(conn, "R08") == [1]


# R09: late or missing affirmation

def test_r09_passes_same_day_affirmation(conn):
    add_trade(conn)
    assert flagged(conn, "R09") == []


@pytest.mark.parametrize("affirmed_at", [None, "2025-10-08 09:00 America/New_York"])
def test_r09_flags_missing_and_late(conn, affirmed_at):
    add_trade(conn, affirmed_at=affirmed_at)
    assert flagged(conn, "R09") == [1]


# 9:00 PM in New York is 01:00 UTC in summer time and 02:00 UTC in winter time.
@pytest.mark.parametrize("trade_date, affirmed_at, expected", [
    ("2025-10-07", "2025-10-08 01:00:00Z", []),
    ("2025-10-07", "2025-10-08 01:00:01Z", [1]),
    ("2025-11-04", "2025-11-05 01:30:00Z", []),
    ("2025-11-04", "2025-11-05 02:00:00Z", []),
    ("2025-11-04", "2025-11-05 02:00:01Z", [1]),
])
def test_r09_edge_cutoff_follows_daylight_saving(conn, trade_date, affirmed_at, expected):
    add_trade(conn, trade_date=trade_date, affirmed_at=affirmed_at)
    assert flagged(conn, "R09") == expected


# R10: unusual price

def add_day_of_trades(conn, last_price, normal_trades=6):
    for row_id in range(1, normal_trades + 1):
        add_trade(conn, row_id=row_id, trade_ref=f"T{row_id}", price="50.00")
    add_trade(conn, row_id=99, trade_ref="T99", price=last_price)


def test_r10_passes_a_normal_price(conn):
    add_day_of_trades(conn, "51.00")
    assert flagged(conn, "R10") == []


@pytest.mark.parametrize("price", ["100.00", "5.00"])
def test_r10_flags_far_too_high_or_low(conn, price):
    add_day_of_trades(conn, price)
    assert flagged(conn, "R10") == [99]


@pytest.mark.parametrize("price, expected", [("60.00", []), ("60.01", [99])])
def test_r10_edge_the_limit_itself_is_allowed(conn, price, expected):
    assert config.PRICE_DEVIATION_LIMIT == 0.20
    add_day_of_trades(conn, price)
    assert flagged(conn, "R10") == expected


def test_r10_edge_too_few_trades_are_skipped(conn):
    add_day_of_trades(conn, "100.00", normal_trades=config.MIN_TRADES_FOR_MEDIAN - 2)
    assert flagged(conn, "R10") == []


def test_r10_edge_each_day_has_its_own_median(conn):
    add_day_of_trades(conn, "50.00")
    for row_id in range(200, 206):
        add_trade(conn, row_id=row_id, trade_date="2025-10-08", price="100.00")
    assert flagged(conn, "R10") == []
