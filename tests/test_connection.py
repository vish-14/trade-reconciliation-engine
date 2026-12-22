from src.db import get_connection


def test_connects_to_postgresql_16():
    with get_connection() as conn:
        assert conn.execute("SELECT 1").fetchone() == (1,)
        # server_version is a number such as 160004, so 160004 // 10000 is 16.
        assert conn.info.server_version // 10000 == 16
