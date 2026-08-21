import pytest

FIXTURES = __import__("pathlib").Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir():
    return FIXTURES


@pytest.fixture(scope="session")
def db_conn():
    """Live Postgres (Docker). Hoppas över om databasen inte svarar."""
    from krets.db import get_conn, init_db

    try:
        conn = get_conn()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Postgres ej tillgänglig: {exc}")
    init_db(conn)
    yield conn
    conn.close()
