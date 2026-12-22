-- Tables for the Trade Data Quality and Reconciliation Engine.
-- There are three groups: reference tables, staging tables and result tables.


-- 1. REFERENCE TABLES
-- This data is trusted, so normal constraints apply.

CREATE TABLE accounts (
    account_id    TEXT PRIMARY KEY,
    account_name  TEXT NOT NULL
);

CREATE TABLE securities (
    security_id    TEXT PRIMARY KEY,
    ticker         TEXT NOT NULL UNIQUE,
    security_name  TEXT NOT NULL
);

CREATE TABLE market_holidays (
    holiday_date  DATE PRIMARY KEY,
    holiday_name  TEXT NOT NULL
);


-- 2. STAGING TABLES
-- This data is NOT trusted. Business columns have no foreign keys, unique
-- constraints or NOT NULL, because a rejected row could never be reported.
-- row_id is our own technical key, so it can safely be a primary key.
-- NUMERIC has no fixed scale here: NUMERIC(18,2) would silently round
-- 100.005 while loading and change the evidence.

CREATE TABLE stg_trades (
    row_id        BIGINT PRIMARY KEY,
    trade_ref     TEXT,
    account_id    TEXT,
    security_id   TEXT,
    side          TEXT,
    quantity      NUMERIC,
    price         NUMERIC,
    gross_amount  NUMERIC,
    currency      TEXT,
    executed_at   TIMESTAMPTZ,
    trade_date    DATE,
    affirmed_at   TIMESTAMPTZ
);

CREATE TABLE stg_settlements (
    row_id           BIGINT PRIMARY KEY,
    settlement_ref   TEXT,
    trade_ref        TEXT,
    quantity         NUMERIC,
    settled_amount   NUMERIC,
    settlement_date  DATE,
    status           TEXT
);


-- 3. RESULT TABLES
-- Our own program writes these, so constraints apply again.

CREATE TABLE check_runs (
    run_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    status        TEXT NOT NULL DEFAULT 'RUNNING'
                  CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED')),
    rows_checked  BIGINT
);

CREATE TABLE findings (
    finding_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id      BIGINT NOT NULL REFERENCES check_runs (run_id),
    rule_id     TEXT NOT NULL,
    severity    TEXT NOT NULL CHECK (severity IN ('HIGH', 'MEDIUM', 'LOW')),
    table_name  TEXT NOT NULL CHECK (table_name IN ('stg_trades', 'stg_settlements')),
    row_id      BIGINT NOT NULL,
    trade_ref   TEXT,             -- can be missing in the bad row itself
    message     TEXT NOT NULL,
    evidence    JSONB NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- One rule reports one row at most once in a run.
    UNIQUE (run_id, rule_id, table_name, row_id)
);

-- The answer key. Only src/evaluate.py may read this table.
CREATE TABLE planted_errors (
    rule_id     TEXT NOT NULL,
    table_name  TEXT NOT NULL,
    row_id      BIGINT NOT NULL,
    PRIMARY KEY (rule_id, table_name, row_id)
);


-- INDEXES
-- Primary keys and UNIQUE constraints already create indexes. The one on findings
-- starts with run_id, rule_id, so it also serves the most common findings filters.

-- R02 was the slowest check. It needs trades sorted by these columns, and this index
-- stores them already sorted. INCLUDE adds trade_ref so the table itself is not read.
-- The timings are in docs/performance.md.
CREATE INDEX stg_trades_same_details_idx
    ON stg_trades (account_id, security_id, side, quantity, price, executed_at, row_id)
    INCLUDE (trade_ref);
