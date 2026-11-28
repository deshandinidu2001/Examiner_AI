from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.db.config import DatabaseSettings
from app.models import Base


def test_database_settings_read_dotenv_with_special_characters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in ("USER", "PASSWORD", "DB", "HOST", "PORT"):
        monkeypatch.delenv(f"POSTGRES_{key}", raising=False)
    password = "synthetic:/?%#@"
    (tmp_path / ".env").write_text(
        f"POSTGRES_PASSWORD='{password}'\nPOSTGRES_DB=synthetic\nREDIS_PORT=56379\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    settings = DatabaseSettings()
    url = settings.url()

    assert url.drivername == "postgresql+psycopg"
    assert url.database == "synthetic"
    assert url.port == 55432
    assert url.password == password
    assert password not in repr(settings)
    assert password not in str(url)


def test_offline_migration_defines_models_indexes_and_bilingual_seed(
    migration_config: Config,
) -> None:
    output = StringIO()
    migration_config.output_buffer = output
    command.upgrade(migration_config, "head", sql=True)
    ddl = output.getvalue()

    required_tables = {
        "subjects",
        "documents",
        "document_pages",
        "papers",
        "questions",
        "mcq_options",
        "rubric_points",
        "topics",
        "textbook_chunks",
        "users",
        "exam_sessions",
        "session_answers",
        "attempts",
        "grades",
        "llm_usage",
    }
    assert required_tables <= Base.metadata.tables.keys()
    assert all(f"CREATE TABLE {table} (" in ddl for table in required_tables)
    assert ddl.index("CREATE EXTENSION IF NOT EXISTS vector") < ddl.index("VECTOR(1024)")
    assert "USING hnsw (embedding vector_cosine_ops)" in ddl
    assert "USING gin (tsv)" in ddl
    assert "('history', 'History', 'ඉතිහාසය')" in ddl
    assert "('science', 'Science', 'විද්‍යාව')" in ddl
