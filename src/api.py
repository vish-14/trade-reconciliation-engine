"""HTTP API and dashboard.

Run:  python -m uvicorn src.api:app
Then open http://127.0.0.1:8000 for the dashboard or /docs for the API page.
"""

from typing import Annotated, Literal

import psycopg
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row

from src import engine
from src.db import ROOT, get_connection

STATIC_DIR = ROOT / "src" / "static"
MAX_BIGINT = 2**63 - 1  # a larger number would not fit in the run_id column

app = FastAPI(title="Trade Reconciliation Engine")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def open_connection():
    """Give each request its own connection and close it afterwards."""
    with get_connection() as conn:
        yield conn


Connection = Annotated[psycopg.Connection, Depends(open_connection)]
RunId = Annotated[int, Path(ge=1, le=MAX_BIGINT)]


@app.exception_handler(psycopg.OperationalError)
def database_error(request: Request, error: psycopg.OperationalError):
    # The real error can contain host and user names, so it is not sent to the caller.
    return JSONResponse(status_code=503, content={"detail": "The database is not available"})


def fetch_all(conn, query, params=None):
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, params).fetchall()


def run_in_background(run_id):
    # The request's connection is already closed by now, so open a new one.
    with get_connection() as conn:
        engine.execute_run(conn, run_id)


@app.get("/health")
def health(conn: Connection):
    conn.execute("SELECT 1")
    return {"status": "ok", "database": "ok"}


@app.post("/v1/run", status_code=202)
def start_run(conn: Connection, background: BackgroundTasks):
    """Start a run and return straight away. Use GET /v1/runs/{run_id} to follow it."""
    run_id = engine.start_run(conn)
    background.add_task(run_in_background, run_id)
    return {"run_id": run_id, "status": "RUNNING"}


@app.get("/v1/runs")
def list_runs(conn: Connection, limit: Annotated[int, Query(ge=1, le=100)] = 20):
    """The most recent runs, newest first."""
    return {"items": fetch_all(
        conn,
        "SELECT run_id, status, started_at, finished_at, rows_checked "
        "FROM check_runs ORDER BY run_id DESC LIMIT %s",
        [limit],
    )}


@app.get("/v1/runs/{run_id}")
def get_run(run_id: RunId, conn: Connection):
    """Status of one run, with the number of findings by rule and by severity."""
    runs = fetch_all(
        conn,
        "SELECT run_id, status, started_at, finished_at, rows_checked FROM check_runs WHERE run_id = %s",
        [run_id],
    )
    if not runs:
        raise HTTPException(status_code=404, detail=f"Run {run_id} does not exist")

    rows = fetch_all(
        conn,
        "SELECT rule_id, severity, COUNT(*) AS total FROM findings WHERE run_id = %s "
        "GROUP BY rule_id, severity ORDER BY rule_id",
        [run_id],
    )
    by_severity = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for row in rows:
        by_severity[row["severity"]] += row["total"]
    return {
        **runs[0],
        "total_findings": sum(by_severity.values()),
        "by_rule": {row["rule_id"]: row["total"] for row in rows},
        "by_severity": by_severity,
    }


# A filter that is not given arrives as NULL, and "NULL IS NULL" lets every row through.
FINDINGS_FILTER = """
    FROM findings
    WHERE (%(run_id)s::BIGINT IS NULL OR run_id = %(run_id)s)
      AND (%(rule_id)s::TEXT IS NULL OR rule_id = %(rule_id)s)
      AND (%(severity)s::TEXT IS NULL OR severity = %(severity)s)
"""


@app.get("/v1/findings")
def list_findings(
    conn: Connection,
    run_id: Annotated[int | None, Query(ge=1, le=MAX_BIGINT)] = None,
    rule_id: Annotated[str | None, Query(pattern=r"^R\d{2}$", description="For example R07")] = None,
    severity: Literal["HIGH", "MEDIUM", "LOW"] | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_BIGINT)] = 0,
):
    params = {"run_id": run_id, "rule_id": rule_id, "severity": severity, "limit": limit, "offset": offset}
    total = conn.execute("SELECT COUNT(*)" + FINDINGS_FILTER, params).fetchone()[0]
    items = fetch_all(
        conn,
        "SELECT finding_id, run_id, rule_id, severity, table_name, row_id, trade_ref, "
        "message, evidence, created_at" + FINDINGS_FILTER
        + "ORDER BY finding_id LIMIT %(limit)s OFFSET %(offset)s",
        params,
    )
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(STATIC_DIR / "index.html")
