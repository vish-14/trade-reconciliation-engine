"""Creates synthetic trades and settlements, with a known set of planted errors.

Run:  python -m src.generator --trades 100000 --seed 42

The steps are:
1. create clean trades, each with a matching settlement
2. pick random trades and make some of them unusual but still valid
3. pick other random trades and plant one error in each
4. write CSV files, including planted_errors.csv (the answer key)
"""

import argparse
import csv
import random
from copy import copy
from dataclasses import dataclass, field, fields
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from operator import attrgetter
from pathlib import Path
from zoneinfo import ZoneInfo

from src.db import ROOT

DATA_DIR = ROOT / "data"
NEW_YORK = ZoneInfo("America/New_York")

# This period contains the end of daylight saving time (2 November 2025), Thanksgiving,
# Christmas and New Year, so the date rules are properly exercised.
FIRST_DAY = date(2025, 10, 1)
LAST_DAY = date(2025, 12, 31)
HOLIDAYS = {
    date(2025, 11, 27): "Thanksgiving Day",
    date(2025, 12, 25): "Christmas Day",
    date(2026, 1, 1): "New Year's Day",
}

# Invented names. Any similarity to a real company is accidental.
NAME_STARTS = [
    "Quillmoor", "Brindlecove", "Vantrellis", "Oskerby", "Tarnwick",
    "Fennimarsh", "Dolverton", "Mirefield", "Pellandor", "Wexcombe",
    "Harrowdene", "Lumsgate", "Corvenby", "Astermere", "Yarrowfen",
    "Thistlegarth", "Ravelstone", "Ondermoor", "Kelverdale", "Sundrahl",
]
ACCOUNT_ENDINGS = [
    "Capital", "Partners", "Pension Plan", "Asset Management", "Growth Fund",
    "Income Fund", "Endowment", "Advisers", "Trust", "Holdings",
]
COMPANY_ENDINGS = ["Foods", "Robotics", "Energy", "Logistics", "Materials"]
NUMBER_OF_SECURITIES = 25

TRADE_MANDATORY = [
    "trade_ref", "account_id", "security_id", "side", "quantity",
    "price", "gross_amount", "currency", "executed_at", "trade_date",
]
SETTLEMENT_MANDATORY = [
    "settlement_ref", "trade_ref", "quantity", "settled_amount", "settlement_date", "status",
]


# The field order matches the column order in sql/schema.sql.
@dataclass(slots=True)
class Trade:
    row_id: int
    trade_ref: str
    account_id: str
    security_id: str
    side: str
    quantity: int
    price: Decimal
    gross_amount: Decimal
    currency: str
    executed_at: datetime
    trade_date: date
    affirmed_at: datetime


@dataclass(slots=True)
class Settlement:
    row_id: int
    settlement_ref: str
    trade_ref: str
    quantity: int
    settled_amount: Decimal
    settlement_date: date
    status: str


@dataclass
class Dataset:
    accounts: list
    securities: list
    trades: list = field(default_factory=list)
    settlements: list = field(default_factory=list)
    planted: list = field(default_factory=list)  # (rule_id, table_name, row_id)
    tricky: dict = field(default_factory=dict)   # name -> trade row_ids, used by tests


def is_business_day(day):
    return day.weekday() < 5 and day not in HOLIDAYS


def next_business_day(day):
    day += timedelta(days=1)
    while not is_business_day(day):
        day += timedelta(days=1)
    return day


def new_york_time(day, clock):
    """Turn a New York date and time into UTC. ZoneInfo handles daylight saving."""
    return datetime.combine(day, clock, tzinfo=NEW_YORK).astimezone(timezone.utc)


def make_accounts():
    names = [f"{start} {end}" for start in NAME_STARTS for end in ACCOUNT_ENDINGS]
    return [(f"ACC{i:04d}", name) for i, name in enumerate(names, start=1)]


def make_securities():
    names = [f"{start} {end}" for end in COMPANY_ENDINGS for start in NAME_STARTS]
    return [
        (f"SEC{i:03d}", f"SYN{i:02d}", name)
        for i, name in enumerate(names[:NUMBER_OF_SECURITIES], start=1)
    ]


def make_daily_prices(rng, securities, days):
    """Give each security a price for each day that moves a little from the day before."""
    prices = {}
    for security_id, _, _ in securities:
        price = rng.uniform(20, 400)
        for day in days:
            price *= 1 + rng.gauss(0, 0.015)
            prices[security_id, day] = price
    return prices


def add_settlement(data, trade):
    """Add the settlement that correctly matches this trade."""
    number = len(data.settlements) + 1
    settlement = Settlement(
        row_id=number,
        settlement_ref=f"STL{number:08d}",
        trade_ref=trade.trade_ref,
        quantity=trade.quantity,
        settled_amount=trade.gross_amount,
        settlement_date=next_business_day(trade.trade_date),
        status="SETTLED",
    )
    data.settlements.append(settlement)
    return settlement


def add_copy(data, original, new_ref):
    """Add a copy of a trade as a new row at the end of the file."""
    trade = copy(original)
    trade.row_id = len(data.trades) + 1
    if new_ref:
        trade.trade_ref = f"TRD{trade.row_id:08d}"
    data.trades.append(trade)
    return trade


def add_clean_trades(rng, data, count):
    all_days = [FIRST_DAY + timedelta(days=n) for n in range((LAST_DAY - FIRST_DAY).days + 1)]
    days = [day for day in all_days if is_business_day(day)]
    daily_prices = make_daily_prices(rng, data.securities, days)
    market_open = {day: new_york_time(day, time(9, 30)) for day in days}

    for number in range(1, count + 1):
        day = rng.choice(days)
        security_id = rng.choice(data.securities)[0]
        price = daily_prices[security_id, day] * (1 + rng.gauss(0, 0.01))
        price = Decimal(f"{price:.2f}")
        quantity = rng.randint(1, 500) * 10
        # The market is open for 6.5 hours, which is 23,400 seconds.
        executed_at = market_open[day] + timedelta(seconds=rng.randint(0, 23_400))
        trade = Trade(
            row_id=number,
            trade_ref=f"TRD{number:08d}",
            account_id=rng.choice(data.accounts)[0],
            security_id=security_id,
            side=rng.choice(["BUY", "SELL"]),
            quantity=quantity,
            price=price,
            gross_amount=quantity * price,
            currency="USD",
            executed_at=executed_at,
            trade_date=day,
            affirmed_at=executed_at + timedelta(minutes=rng.randint(5, 240)),
        )
        data.trades.append(trade)
        add_settlement(data, trade)


def add_tricky_valid_records(rng, data, chosen, count):
    """Change some trades so they look suspicious but are still correct."""
    similar = []
    for original in chosen[:count]:
        trade = add_copy(data, original, new_ref=True)
        trade.executed_at += timedelta(minutes=10)
        trade.affirmed_at += timedelta(minutes=10)
        add_settlement(data, trade)
        similar.append(trade.row_id)

    rounding = []
    for trade in chosen[count:2 * count]:
        difference = Decimal(rng.randint(1, 9)) / 1000  # 0.001 to 0.009
        data.settlements[trade.row_id - 1].settled_amount += rng.choice([-1, 1]) * difference
        rounding.append(trade.row_id)

    affirmed = []
    for trade in chosen[2 * count:]:
        trade.affirmed_at = new_york_time(trade.trade_date, time(20, 59))
        affirmed.append(trade.row_id)

    # Trades before a weekend or holiday already exist among the clean trades.
    data.tricky = {
        "similar_10_minutes_apart": similar,
        "amount_within_tolerance": rounding,
        "affirmed_one_minute_early": affirmed,
    }


# Each function below plants one kind of error.
# "trade" is a clean trade, "settlement" is its matching record and "i" counts from 0.
# It returns the table and row_id that a correct check should report.

def plant_r01(rng, data, trade, settlement, i):
    duplicate = add_copy(data, trade, new_ref=False)
    if i % 3 == 0:  # some duplicates are resent with a changed quantity
        duplicate.quantity += 10
        duplicate.gross_amount = duplicate.quantity * duplicate.price
    return "stg_trades", duplicate.row_id


def plant_r02(rng, data, trade, settlement, i):
    second = add_copy(data, trade, new_ref=True)
    second.executed_at += timedelta(seconds=rng.randint(1, 60))
    add_settlement(data, second)
    return "stg_trades", second.row_id


def plant_r03(rng, data, trade, settlement, i):
    if i % 5 == 0:  # one in five is on the settlement side
        setattr(settlement, SETTLEMENT_MANDATORY[i // 5 % len(SETTLEMENT_MANDATORY)], None)
        return "stg_settlements", settlement.row_id
    trade_number = i - i // 5 - 1  # counts only the trades: 0, 1, 2, ...
    setattr(trade, TRADE_MANDATORY[trade_number % len(TRADE_MANDATORY)], None)
    return "stg_trades", trade.row_id


def plant_r04(rng, data, trade, settlement, i):
    if i % 2 == 0:
        trade.account_id = f"ACC{rng.randint(9000, 9999)}"
    else:
        trade.security_id = f"SEC{rng.randint(900, 999)}"
    return "stg_trades", trade.row_id


def plant_r05(rng, data, trade, settlement, i):
    data.settlements[settlement.row_id - 1] = None  # removed when the files are written
    return "stg_trades", trade.row_id


def plant_r06(rng, data, trade, settlement, i):
    orphan = add_settlement(data, trade)
    orphan.trade_ref = f"TRD9{orphan.row_id:07d}"
    return "stg_settlements", orphan.row_id


def plant_r07(rng, data, trade, settlement, i):
    if i % 2 == 0:
        settlement.quantity += rng.choice([-1, 1]) * rng.randint(1, 9)
    else:
        difference = Decimal(rng.randint(2, 50_000)) / 100  # 0.02 to 500.00
        settlement.settled_amount += difference
    return "stg_trades", trade.row_id


def plant_r08(rng, data, trade, settlement, i):
    correct = settlement.settlement_date
    wrong_dates = [
        trade.trade_date,                       # settled on the same day
        trade.trade_date + timedelta(days=1),   # weekend or holiday was ignored
        next_business_day(correct),             # one business day late
    ]
    settlement.settlement_date = rng.choice([d for d in wrong_dates if d != correct])
    return "stg_settlements", settlement.row_id


def plant_r09(rng, data, trade, settlement, i):
    if i % 2 == 0:
        trade.affirmed_at = None
    else:
        cutoff = new_york_time(trade.trade_date, time(21, 0))
        trade.affirmed_at = cutoff + timedelta(minutes=rng.randint(1, 600))
    return "stg_trades", trade.row_id


def plant_r10(rng, data, trade, settlement, i):
    # Wrong by 15 to 60 percent. The generator does not look at the limit in config.py,
    # so the check can miss the smaller ones.
    change = rng.choice([-1, 1]) * rng.uniform(0.15, 0.60)
    trade.price = Decimal(f"{float(trade.price) * (1 + change):.2f}")
    trade.gross_amount = trade.quantity * trade.price
    settlement.settled_amount = trade.gross_amount
    return "stg_trades", trade.row_id


PLANTERS = {
    "R01": plant_r01, "R02": plant_r02, "R03": plant_r03, "R04": plant_r04,
    "R05": plant_r05, "R06": plant_r06, "R07": plant_r07, "R08": plant_r08,
    "R09": plant_r09, "R10": plant_r10,
}


def generate(trade_count=100_000, seed=42, errors_per_rule=50):
    """Build the whole dataset in memory. The same arguments always give the same data."""
    rng = random.Random(seed)
    data = Dataset(accounts=make_accounts(), securities=make_securities())

    # R01, R02 and the "similar" records each add extra trades, so start with fewer.
    clean_count = trade_count - 3 * errors_per_rule
    tricky_needed = 3 * errors_per_rule
    errors_needed = len(PLANTERS) * errors_per_rule
    if clean_count < tricky_needed + errors_needed:
        raise ValueError(f"Use at least {16 * errors_per_rule} trades for {errors_per_rule} errors per rule")

    add_clean_trades(rng, data, clean_count)

    # sample() never repeats a trade, so each trade gets at most one change.
    chosen = rng.sample(data.trades, tricky_needed + errors_needed)
    add_tricky_valid_records(rng, data, chosen[:tricky_needed], errors_per_rule)

    victims = iter(chosen[tricky_needed:])
    for rule_id, plant in PLANTERS.items():
        for i in range(errors_per_rule):
            trade = next(victims)
            settlement = data.settlements[trade.row_id - 1]
            table_name, row_id = plant(rng, data, trade, settlement, i)
            data.planted.append((rule_id, table_name, row_id))

    data.settlements = [s for s in data.settlements if s is not None]
    return data


def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)  # None is written as an empty value


def write_dataset(data, folder=DATA_DIR):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "accounts.csv", ["account_id", "account_name"], data.accounts)
    write_csv(folder / "securities.csv", ["security_id", "ticker", "security_name"], data.securities)
    write_csv(folder / "market_holidays.csv", ["holiday_date", "holiday_name"], HOLIDAYS.items())
    write_csv(folder / "planted_errors.csv", ["rule_id", "table_name", "row_id"], data.planted)
    for name, record_type, records in [
        ("stg_trades", Trade, data.trades),
        ("stg_settlements", Settlement, data.settlements),
    ]:
        columns = [f.name for f in fields(record_type)]
        write_csv(folder / f"{name}.csv", columns, map(attrgetter(*columns), records))


def main():
    parser = argparse.ArgumentParser(description="Create synthetic trades and settlements.")
    parser.add_argument("--trades", type=int, default=100_000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--errors-per-rule", type=int, default=50)
    args = parser.parse_args()
    try:
        data = generate(args.trades, args.seed, args.errors_per_rule)
    except ValueError as error:
        parser.error(str(error))
    write_dataset(data)
    print(f"Wrote {len(data.trades):,} trades, {len(data.settlements):,} settlements "
          f"and {len(data.planted):,} planted errors to {DATA_DIR}")


if __name__ == "__main__":
    main()
