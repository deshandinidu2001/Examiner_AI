from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from psycopg import connect, sql
from sqlalchemy import Engine, create_engine

from app.db.config import DatabaseSettings

ROOT = Path(__file__).resolve().parents[3]


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-postgres", action="store_true", help="Run database tests on fresh local databases."
    )


@pytest.fixture
def migration_config() -> Config:
    return Config(str(ROOT / "alembic.ini"))


@pytest.fixture
def postgres_engine(pytestconfig: pytest.Config) -> Iterator[Engine]:
    if not pytestconfig.getoption("--run-postgres"):
        pytest.skip("Requires the local PostgreSQL service and --run-postgres.")

    url = DatabaseSettings(_env_file=ROOT / ".env").url()
    name = f"examiner_test_{uuid4().hex}"
    identifier = sql.Identifier(name)
    engine = create_engine(url.set(database=name))
    with connect(
        host=url.host,
        port=url.port,
        user=url.username,
        password=url.password,
        dbname="postgres",
        autocommit=True,
    ) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            yield engine
        finally:
            engine.dispose()
            admin.execute(sql.SQL("DROP DATABASE {}").format(identifier))
