import os
from urllib.parse import urlparse, urlunparse

import pytest

MUTABLE_TABLES = (
    "reanswer_citations", "turn_citations", "turn_reanswers", "conversation_turns",
    "venue_corrections", "desk_conversations", "jobs", "policy_revisions",
)


def _replace_dbname(url: str, dbname: str) -> str:
    parts = urlparse(url)
    return urlunparse(parts._replace(path="/" + dbname))


@pytest.fixture(scope="session")
def service():
    """Provision an isolated wangxu_test database.

    Skips the whole module when no PostgreSQL is available so the suite stays
    optional in environments without DATABASE_URL.
    """
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL not configured; integration tests need PostgreSQL")
    original_url = url
    test_url = _replace_dbname(url, "wangxu_test")
    admin_url = _replace_dbname(url, "postgres")

    import psycopg

    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute("DROP DATABASE IF EXISTS wangxu_test")
        admin.execute("CREATE DATABASE wangxu_test")

    os.environ["DATABASE_URL"] = test_url
    from core.bootstrap import migrate
    from core.db import transaction
    from domain.seed import seed

    migrate()
    with transaction() as conn:
        seed(conn)
    try:
        yield
    finally:
        os.environ["DATABASE_URL"] = original_url
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute("DROP DATABASE IF EXISTS wangxu_test")


@pytest.fixture
def db(service):
    from core.db import transaction
    from domain.seed import seed

    with transaction() as conn:
        conn.execute("TRUNCATE " + ", ".join(MUTABLE_TABLES) + " RESTART IDENTITY CASCADE")
        seed(conn)
    return transaction
