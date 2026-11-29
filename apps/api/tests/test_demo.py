import json
from pathlib import Path
from unittest.mock import patch

import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.guardrails.policy import StudyPolicy
from app.models import McqOption, Paper, RubricPoint, Topic
from app.routers.auth import textbook_file
from app.schemas.study import AskRequest
from app.services.demo import DEMO_PDF, SLUG, DemoModel, DemoSearch
from app.services.study import StudyService
from sample_data import seed


@pytest.mark.integration
def test_demo_seeds_once_and_cites_sinhala_page(
    postgres_engine: Engine, migration_config: Config, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EXAMINER_DEMO_MODE", "true")
    DEMO_PDF.parent.mkdir(parents=True)
    with pymupdf.open() as book:
        book.new_page()
        book.new_page()
        book.save(DEMO_PDF)
    fixture = json.loads(seed.FIXTURE.read_text(encoding="utf-8"))
    with patch.object(seed, "auth_engine", return_value=postgres_engine):
        subject_id = seed.initialize(fixture)
        assert seed.initialize(fixture) == subject_id
    with Session(postgres_engine) as db:
        topic = db.scalar(select(Topic).where(Topic.subject_id == subject_id))
        assert db.scalar(select(func.count(Paper.id))) == 2
        assert db.scalar(select(func.count(McqOption.id)).where(McqOption.is_correct)) == 2
        assert db.scalar(select(func.count(RubricPoint.id))) == 4
    model = DemoModel()
    service = StudyService(DemoSearch(postgres_engine), model, policy=StudyPolicy(model))
    result = service.answer(AskRequest(
        question="වැසි ජලය ගබඩා කරන්නේ කෙසේද?", subject=SLUG, language="si", topic_id=topic.id,
    ))
    assert not result.refused
    assert result.citations[0].pdf_page == 2
    assert result.answer == fixture["pages"][1]["passage"]
    assert textbook_file(tmp_path, SLUG, DEMO_PDF.as_posix()) == tmp_path / DEMO_PDF
