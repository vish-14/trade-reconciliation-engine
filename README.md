# Trade Reconciliation Engine

When two firms agree a trade in US shares, the trade is recorded that day. One business
day later the shares and the money change hands, and that is recorded separately as a
settlement. The two records should agree. If a settlement is missing, an amount is
different or the same trade was sent twice, someone has to find out before money goes to
the wrong place.

This project does the finding. It loads trades and settlements into PostgreSQL, runs ten
checks written in plain SQL, and saves each problem with the values that prove it. A small
web page shows the results.

It also tests itself. 500 known errors are hidden in 100,000 generated trades, and an
evaluation counts how many the checks found and how many findings were wrong.

All data is synthetic, with invented accounts and companies. This is a personal project
and is not connected to DTCC.

![Dashboard showing findings by rule, with one amount mismatch opened](docs/dashboard.jpg)

## How it fits together

```mermaid
flowchart LR
    G[generator.py] -->|CSV| L[loader.py]
    L -->|COPY| S[(trades, settlements)]
    L --> P[(planted_errors)]
    S --> E[engine.py + sql/checks]
    E --> F[(findings)]
    F --> A[api.py + dashboard]
    F --> V[evaluate.py]
    P --> V
```

The checks never read `planted_errors`. A test fails if any file other than the generator,
the loader and the evaluation mentions it.

## Tech stack

| Tool | Used for |
|------|----------|
| PostgreSQL 16 | Stores the data and runs every check |
| SQL | The checks: window functions, anti-joins, time zone handling, medians |
| Python 3.11+ | Generates data, loads it, runs the checks, measures accuracy |
| psycopg 3 | Connects Python to PostgreSQL and streams files in with `COPY` |
| FastAPI, uvicorn | The API, and serving the dashboard |
| HTML, CSS, JavaScript | The dashboard, with no framework |
| pytest, httpx | Tests against a real PostgreSQL database |
| Docker Compose | Runs PostgreSQL locally |
| GitHub Actions | Runs the tests on every push |

There is no ORM and no pandas. The checks are SQL files that can be read on their own.

## Components

| File | What it does |
|------|--------------|
| [sql/schema.sql](sql/schema.sql) | Tables and indexes |
| [sql/checks/](sql/checks) | One SQL file per rule, each starting with its purpose and an example |
| [src/generator.py](src/generator.py) | Creates trades and settlements, and plants the errors. The same seed gives the same data |
| [src/loader.py](src/loader.py) | Loads the CSV files. If one file fails, nothing changes |
| [src/engine.py](src/engine.py) | Runs the checks and saves the findings |
| [src/evaluate.py](src/evaluate.py) | Compares the findings with the planted errors |
| [src/api.py](src/api.py) | API for starting runs and reading findings |
| [src/static/](src/static) | The dashboard page |
| [src/benchmark.py](src/benchmark.py) | Times each check at different data sizes |
| [src/config.py](src/config.py) | Settings for the price rule |
| [src/db.py](src/db.py) | Opens database connections |

## Checks

| Rule | Finds | Severity |
|------|-------|----------|
| [R01](sql/checks/R01_duplicate_trade_ref.sql) | Same `trade_ref` used again; the later copies are reported | HIGH |
| [R02](sql/checks/R02_possible_double_booking.sql) | Same account, security, side, quantity and price within 60 seconds, under a different reference | MEDIUM |
| [R03](sql/checks/R03_missing_mandatory_field.sql) | Missing mandatory field | HIGH |
| [R04](sql/checks/R04_unknown_account_or_security.sql) | Unknown account or security | HIGH |
| [R05](sql/checks/R05_trade_without_settlement.sql) | Trade with no settlement | HIGH |
| [R06](sql/checks/R06_settlement_without_trade.sql) | Settlement with no trade | HIGH |
| [R07](sql/checks/R07_quantity_or_amount_mismatch.sql) | Quantity differs, or amount differs by more than 0.01 | HIGH |
| [R08](sql/checks/R08_settlement_not_t_plus_1.sql) | Settlement date is not the next business day (T+1) | MEDIUM |
| [R09](sql/checks/R09_late_or_missing_affirmation.sql) | Not affirmed by 9:00 PM New York time on the trade date | MEDIUM |
| [R10](sql/checks/R10_unusual_price.sql) | Price more than 20% from that security's median for the day | LOW |

## Running it

Needs Docker and Python 3.11 or newer. Commands are for PowerShell.

```powershell
Copy-Item .env.example .env
docker compose up -d --wait
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python -m src.generator --trades 100000 --seed 42
python -m src.loader
python -m src.engine
python -m src.evaluate
python -m uvicorn src.api:app
```

The dashboard is then at http://127.0.0.1:8000 and the API description at
http://127.0.0.1:8000/docs. Run the tests with `python -m pytest`. They use their own
database.

`sql/schema.sql` runs only when the database is first created. After changing it, run
`docker compose down -v` (this deletes the data) and start the database again.

### API

| Request | Returns |
|---------|---------|
| `POST /v1/run` | Starts a run and returns its `run_id` |
| `GET /v1/runs` | Recent runs |
| `GET /v1/runs/{run_id}` | Status, and counts by rule and severity |
| `GET /v1/findings` | Findings; filter by `run_id`, `rule_id`, `severity`; page with `limit`, `offset` |
| `GET /health` | Whether the database can be reached |

## Results

### Accuracy

100,000 trades, seed 42, 50 planted errors per rule:

| Rule | Correct | Missed | Second findings | False positives | Precision | Recall |
|------|---:|---:|---:|---:|---:|---:|
| R01 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R02 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R03 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R04 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R05 | 50 | 0 | 2 | 0 | 96.2% | 100.0% |
| R06 | 50 | 0 | 4 | 0 | 92.6% | 100.0% |
| R07 | 50 | 0 | 17 | 0 | 74.6% | 100.0% |
| R08 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R09 | 50 | 0 | 0 | 0 | 100.0% | 100.0% |
| R10 | 42 | 8 | 0 | 0 | 100.0% | 84.0% |
| **Overall** | **492** | **8** | **23** | **0** | **95.5%** | **98.4%** |

**Second findings** are real problems that a planted error caused under another rule. They
were not planted themselves, so they count against precision.

- 17 under R07: a duplicate trade (R01) arrived with a different quantity, so it also
  disagrees with the settlement.
- 4 under R06: a trade lost its reference (R03), so its settlement matches nothing.
- 2 under R05: a settlement lost its reference (R03), so its trade looks unsettled.

**The 8 missed errors** are all in R10. Planted price errors are between 15% and 60%, and
the limit is 20%, so small ones pass. A lower limit would catch more, but would also flag
normal price moves in a real market. The limit is in `src/config.py`.

**Nine rules at 100% recall is a sign of tidy data, not of perfect checks.** The same
person wrote the generator and the checks, so both share the same idea of what an error
looks like. To limit this, the checks cannot see the answer key, the generator works out
dates in Python separately from the SQL, and each rule has hand-written test cases. Real
data would still contain errors nobody planned for.

### Speed

Time for all ten checks, on a laptop with PostgreSQL in Docker:

| Trades | Before the index | After the index |
|---:|---:|---:|
| 10,000 | 0.420 s | 0.282 s |
| 100,000 | 2.226 s | 1.422 s |
| 500,000 | 13.181 s | 7.958 s |

The slowest check was R02, at 3.412 seconds for 500,000 trades. It sorted the whole table
and spilled to disk. An index in the same order removed the sort and brought it to 0.535
seconds, at the cost of slower loading. Some of the total improvement is normal variation
between runs. The timings per rule and the query plans are in
[docs/performance.md](docs/performance.md).
