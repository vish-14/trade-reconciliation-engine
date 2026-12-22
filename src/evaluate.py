"""Compares the findings of a run with the planted errors.

Run:  python -m src.evaluate            (latest completed run)
      python -m src.evaluate --run-id 3

A finding is correct when its rule_id, table_name and row_id match a planted error.
This is the only program that reads planted_errors, apart from the loader that fills it.
"""

import argparse
from collections import Counter

from src.db import get_connection

# One planted error can cause a genuine second finding under another rule. This query
# finds the planted error behind such a finding:
#   1. the same row has a planted error of another rule
#   2. a trade lost its trade_ref (R03), so its settlement has no matching trade (R06)
#   3. a settlement lost its trade_ref (R03), so its trade has no settlement (R05)
# In 2 and 3 the reference is gone, so the pair is matched by quantity and amount.
SECOND_FINDINGS = """
    SELECT f.rule_id, f.table_name, f.row_id, p.rule_id AS cause
    FROM findings AS f
    JOIN planted_errors AS p
      ON p.table_name = f.table_name AND p.row_id = f.row_id AND p.rule_id <> f.rule_id
    WHERE f.run_id = %(run_id)s

    UNION

    SELECT f.rule_id, f.table_name, f.row_id, p.rule_id
    FROM findings AS f
    JOIN stg_settlements AS s ON s.row_id = f.row_id
    JOIN stg_trades AS t
      ON t.trade_ref IS NULL AND t.quantity = s.quantity AND t.gross_amount = s.settled_amount
    JOIN planted_errors AS p
      ON p.rule_id = 'R03' AND p.table_name = 'stg_trades' AND p.row_id = t.row_id
    WHERE f.run_id = %(run_id)s AND f.rule_id = 'R06' AND f.table_name = 'stg_settlements'

    UNION

    SELECT f.rule_id, f.table_name, f.row_id, p.rule_id
    FROM findings AS f
    JOIN stg_trades AS t ON t.row_id = f.row_id
    JOIN stg_settlements AS s
      ON s.trade_ref IS NULL AND s.quantity = t.quantity AND s.settled_amount = t.gross_amount
    JOIN planted_errors AS p
      ON p.rule_id = 'R03' AND p.table_name = 'stg_settlements' AND p.row_id = s.row_id
    WHERE f.run_id = %(run_id)s AND f.rule_id = 'R05' AND f.table_name = 'stg_trades'
"""


def divide(top, bottom):
    return top / bottom if bottom else None


def score(planted, correct, second, false_positives):
    """Second findings are not planted errors, so they lower precision like any other."""
    return {
        "planted": planted,
        "correct": correct,
        "missed": planted - correct,
        "second": second,
        "false_positives": false_positives,
        "precision": divide(correct, correct + second + false_positives),
        "recall": divide(correct, planted),
    }


def evaluate(conn, run_id):
    planted = set(conn.execute("SELECT rule_id, table_name, row_id FROM planted_errors"))
    found = set(conn.execute(
        "SELECT rule_id, table_name, row_id FROM findings WHERE run_id = %s", [run_id]
    ))
    causes = {
        (rule_id, table_name, row_id): cause
        for rule_id, table_name, row_id, cause in conn.execute(SECOND_FINDINGS, {"run_id": run_id})
    }

    correct = found & planted
    extra = found - planted
    second = {finding for finding in extra if finding in causes}
    false_positives = extra - second

    def count(findings, rule_id):
        return sum(1 for finding in findings if finding[0] == rule_id)

    rules = {}
    for rule_id in sorted({finding[0] for finding in planted | found}):
        rules[rule_id] = score(*(count(group, rule_id) for group in (planted, correct, second, false_positives)))

    return {
        "rules": rules,
        "overall": score(len(planted), len(correct), len(second), len(false_positives)),
        "missed": sorted(planted - found),
        "false_positives": sorted(false_positives),
        "second_findings": Counter((finding[0], causes[finding]) for finding in second),
    }


def percent(value):
    return "n/a" if value is None else f"{100 * value:.1f}%"


def print_report(run_id, report):
    print(f"Evaluation of run {run_id}\n")
    print(f"{'Rule':<8}{'Planted':>8}{'Correct':>8}{'Missed':>8}{'Second':>8}{'False+':>8}{'Precision':>11}{'Recall':>9}")
    for name, s in [*report["rules"].items(), ("Overall", report["overall"])]:
        print(f"{name:<8}{s['planted']:>8}{s['correct']:>8}{s['missed']:>8}{s['second']:>8}"
              f"{s['false_positives']:>8}{percent(s['precision']):>11}{percent(s['recall']):>9}")

    print("\nSecond findings (genuine, caused by an error planted under another rule):")
    for (rule_id, cause), number in sorted(report["second_findings"].items()):
        print(f"  {number:>3} {rule_id} findings caused by a planted {cause} error")
    if not report["second_findings"]:
        print("  none")

    for title, key in [("Missed errors", "missed"), ("False positives", "false_positives")]:
        rows = report[key]
        print(f"\n{title}: {len(rows)}")
        for rule_id, table_name, row_id in rows[:20]:
            print(f"  {rule_id} {table_name} row {row_id}")
        if len(rows) > 20:
            print(f"  ... and {len(rows) - 20} more")


def main():
    parser = argparse.ArgumentParser(description="Measure precision and recall.")
    parser.add_argument("--run-id", type=int, help="default: the latest completed run")
    args = parser.parse_args()
    with get_connection() as conn:
        run_id = conn.execute(
            "SELECT MAX(run_id) FROM check_runs WHERE status = 'COMPLETED' AND run_id = COALESCE(%s, run_id)",
            [args.run_id],
        ).fetchone()[0]
        if run_id is None:
            parser.error("no completed run found; run python -m src.engine first")
        print_report(run_id, evaluate(conn, run_id))


if __name__ == "__main__":
    main()
