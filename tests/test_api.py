import pytest
from fastapi.testclient import TestClient

from src.api import app
from tests.helpers import add_settlement, add_trade


@pytest.fixture
def client(conn):
    """Three trades: T1 is fine, T2 was never affirmed, T3 has no settlement."""
    add_trade(conn, row_id=1, trade_ref="T1")
    add_settlement(conn, row_id=1, trade_ref="T1")
    add_trade(conn, row_id=2, trade_ref="T2", quantity=200, affirmed_at=None)
    add_settlement(conn, row_id=2, trade_ref="T2", quantity=200)
    add_trade(conn, row_id=3, trade_ref="T3", quantity=300)
    conn.commit()
    return TestClient(app)


@pytest.fixture
def run_id(client):
    # The test client waits for background tasks, so the run is finished after this call.
    response = client.post("/v1/run")
    assert response.status_code == 202
    return response.json()["run_id"]


def test_health(client):
    response = client.get("/health")
    assert (response.status_code, response.json()["database"]) == (200, "ok")


def test_health_reports_a_database_problem(client, monkeypatch):
    monkeypatch.setenv("POSTGRES_PORT", "1")  # nothing listens here
    response = client.get("/health")
    assert response.status_code == 503
    assert response.json() == {"detail": "The database is not available"}


def test_run_status_and_counts(client, run_id):
    run = client.get(f"/v1/runs/{run_id}").json()
    assert run["status"] == "COMPLETED"
    assert run["rows_checked"] == 5
    assert run["by_rule"] == {"R05": 1, "R09": 1}
    assert run["by_severity"] == {"HIGH": 1, "MEDIUM": 1, "LOW": 0}
    assert run["total_findings"] == 2


def test_runs_are_listed_newest_first(client, run_id):
    second = client.post("/v1/run").json()["run_id"]
    assert [run["run_id"] for run in client.get("/v1/runs").json()["items"]] == [second, run_id]


def test_unknown_run_is_404(client):
    response = client.get("/v1/runs/999")
    assert (response.status_code, response.json()["detail"]) == (404, "Run 999 does not exist")


@pytest.mark.parametrize("filters, expected", [
    ({}, ["R05", "R09"]),
    ({"rule_id": "R09"}, ["R09"]),
    ({"severity": "HIGH"}, ["R05"]),
    ({"rule_id": "R09", "severity": "HIGH"}, []),
    ({"run_id": 999}, []),
])
def test_findings_filters(client, run_id, filters, expected):
    body = client.get("/v1/findings", params=filters).json()
    assert [item["rule_id"] for item in body["items"]] == expected
    assert body["total"] == len(expected)


def test_findings_pagination(client, run_id):
    pages = [client.get("/v1/findings", params={"limit": 1, "offset": n}).json() for n in range(3)]
    assert [page["total"] for page in pages] == [2, 2, 2]
    assert [[item["rule_id"] for item in page["items"]] for page in pages] == [["R05"], ["R09"], []]


@pytest.mark.parametrize("url", [
    "/v1/runs/abc",
    "/v1/runs/0",
    f"/v1/runs/{10**30}",
    "/v1/findings?severity=URGENT",
    "/v1/findings?limit=0",
    "/v1/findings?limit=5000",
    "/v1/findings?offset=-1",
    "/v1/findings?rule_id=R01' OR '1'='1",
])
def test_bad_input_is_422(client, url):
    assert client.get(url).status_code == 422


def test_dashboard_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Trade Reconciliation" in response.text
