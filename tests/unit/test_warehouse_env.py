from __future__ import annotations

import pytest

pytest.importorskip("psycopg")

from energygrid.warehouse import dbt_env  # noqa: E402


@pytest.mark.parametrize(
    ("uri", "host", "port"),
    [
        ("postgresql://postgres:@127.0.0.1:3026/postgres", "127.0.0.1", "3026"),
        ("postgresql://postgres:@/postgres?host=/tmp/pg", "/tmp/pg", "5432"),
    ],
)
def test_dbt_env_handles_tcp_and_socket_addresses(uri: str, host: str, port: str) -> None:
    env = dbt_env(uri)
    assert (env["PGHOST"], env["PGPORT"], env["POSTGRES_DB"]) == (host, port, "postgres")
