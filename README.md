# Trade Data Quality and Reconciliation Engine

This project loads US securities trades and settlements into PostgreSQL, runs SQL checks
to find errors, and stores each finding with evidence. It then measures its accuracy
against a list of errors that were planted on purpose.

All data is synthetic. Account and company names are invented. This is a student project
and it is not connected to DTCC in any way.

**Status:** Phase 1 of 8 is done (database, schema and connection test). Sections marked
"planned" are not built yet.

## The problem

A trade is recorded when it is agreed. A settlement is recorded when the shares and the
money change hands. The two records should match. When a record is missing, duplicated or
different, someone has to find the reason before the trade can settle correctly.

This project finds such problems automatically and shows the values that prove each one.

## Architecture

```mermaid
flowchart LR
    G[generator.py] -->|CSV files| L[loader.py]
    L -->|COPY| S[(Staging tables)]
    S --> E[engine.py]
    R[(Reference tables)] --> E
    C[sql/checks] --> E
    E --> F[(findings)]
    F --> V[evaluate.py]
    P[(planted_errors)] --> V
    F --> A[api.py]
```

Only the database exists today. The Python programs in the diagram are planned.

## Setup

You need Docker Desktop and Python 3.11 or newer. These commands are for PowerShell.

```powershell
Copy-Item .env.example .env
docker compose up -d --wait
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```

PostgreSQL runs `sql/schema.sql` only when its data volume is empty. To apply a schema
change, reset the database. This deletes all data in it:

```powershell
docker compose down -v
docker compose up -d --wait
```

## Rules

All rules are planned.

| Rule | What it finds | Severity |
|------|---------------|----------|
| R01 | Duplicate trade_ref | HIGH |
| R02 | Possible double booking | MEDIUM |
| R03 | Missing mandatory field | HIGH |
| R04 | Unknown account or security | HIGH |
| R05 | Trade with no settlement record | HIGH |
| R06 | Settlement with no matching trade | HIGH |
| R07 | Quantity or amount differs between trade and settlement | HIGH |
| R08 | Settlement date is not T+1 | MEDIUM |
| R09 | Late or missing affirmation | MEDIUM |
| R10 | Unusual price | LOW |

## Results

Planned. Numbers will be added only after the evaluation has been run.

## Design decisions

**Staging tables accept bad data.** `stg_trades` and `stg_settlements` have no foreign
keys, unique constraints or NOT NULL on their business columns. With those constraints,
PostgreSQL would reject a bad row and there would be nothing left to report. The row is
loaded first, and the checks then explain what is wrong with it.

**Column types are still enforced.** A value such as `abc` in a price column is rejected
while loading. This project checks business errors, not badly formatted files.

**Money uses NUMERIC, not FLOAT.** FLOAT cannot store many decimal values exactly, so
small errors would appear in comparisons. The staging columns have no fixed scale because
`NUMERIC(18,2)` would silently round the incoming value.

**The answer key is separate.** Planted errors are stored in `planted_errors`. Only the
evaluation reads that table. The checks never use it.

## Limitations

- The data is synthetic, so it is simpler than real market data.
- More limitations will be recorded as the project is built.

## Future work

Planned.
