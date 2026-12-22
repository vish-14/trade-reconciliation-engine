"""Times each check at several data sizes.

Run:  python -m src.benchmark
      python -m src.benchmark --sizes 500000 --explain R02

It uses its own database (trade_quality_bench), so the main data is not touched.
Each check runs three times and the middle time is reported.
"""

import argparse
import tempfile
import time
from statistics import median

from src.db import get_connection, recreate_database
from src.engine import PARAMETERS, load_checks
from src.generator import generate, write_dataset
from src.loader import load_all

DATABASE = "trade_quality_bench"
REPEATS = 3


def time_check(conn, query):
    seconds = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        conn.execute(query, PARAMETERS).fetchall()
        seconds.append(time.perf_counter() - start)
    return median(seconds)


def main():
    parser = argparse.ArgumentParser(description="Time each check.")
    parser.add_argument("--sizes", type=int, nargs="+", default=[10_000, 100_000, 500_000])
    parser.add_argument("--explain", metavar="RULE", help="also print EXPLAIN ANALYZE for this rule")
    args = parser.parse_args()

    checks = load_checks()
    results = {rule_id: [] for rule_id in checks}
    load_times = []
    recreate_database(DATABASE)

    with get_connection(DATABASE) as conn:
        for size in args.sizes:
            with tempfile.TemporaryDirectory() as folder:
                write_dataset(generate(size), folder)
                start = time.perf_counter()
                load_all(conn, folder)
                load_times.append(time.perf_counter() - start)
            for rule_id, query in checks.items():
                results[rule_id].append(time_check(conn, query))
            conn.commit()

        print("| Seconds | " + " | ".join(f"{size:,} trades" for size in args.sizes) + " |")
        print("|---|" + "---:|" * len(args.sizes))
        for name, times in [*results.items(), ("All checks", [sum(t) for t in zip(*results.values())]),
                            ("Load with COPY", load_times)]:
            print(f"| {name} | " + " | ".join(f"{t:.3f}" for t in times) + " |")

        if args.explain:
            print(f"\nEXPLAIN ANALYZE for {args.explain} at {args.sizes[-1]:,} trades\n")
            plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS) " + checks[args.explain], PARAMETERS)
            for (line,) in plan:
                print(line)


if __name__ == "__main__":
    main()
