from datetime import UTC, datetime

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Document, Lesson, Subject, TextbookChunk, User
from app.routers.exam import utc_now
from app.services.auth import auth_engine, current_user
from app.services.readiness_bank import BANK, VERSION


def test_each_core_diagnostic_has_six_distinct_questions_and_three_chapters() -> None:
    assert set(BANK) == {
        "science",
        "mathematics",
        "history",
        "buddhism-education",
        "sinhala",
        "english",
    }
    for topics in BANK.values():
        assert len({(topic.grade, topic.chapter) for topic in topics}) == 3
        items = [item for topic in topics for item in topic.items]
        assert len({item.stem for item in items}) == 6
        assert all(0 <= item.correct < 4 and len(set(item.choices)) == 4 for item in items)


@pytest.mark.integration
def test_readiness_scores_privately_and_prioritizes_the_linked_lesson(
    postgres_engine,
    migration_config,
    monkeypatch,
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as db, db.begin():
        subject_id = db.scalar(select(Subject.id).where(Subject.slug == "science"))
        owner = User(email="readiness@example.org", password_hash="unused")
        other = User(email="other-readiness@example.org", password_hash="unused")
        sha = "a" * 64
        document = Document(
            subject_id=subject_id,
            type="textbook",
            path="original reading fixture.pdf",
            sha256=sha,
            status="extracted",
        )
        db.add_all([owner, other, document])
        db.flush()
        lesson = Lesson(
            document_id=document.id,
            source_sha256=sha,
            grade=10,
            chapter="3",
            language="si",
            title="පදාර්ථය",
            description="මූලද්‍රව්‍ය ගැන පාඩම",
            content={},
            published=True,
        )
        db.add_all(
            [
                lesson,
                TextbookChunk(
                    document_id=document.id,
                    source_sha256=sha,
                    book=lesson.title,
                    chapter="3",
                    pdf_page=1,
                    position=1,
                    language="si",
                    text="පරමාණු පිළිබඳ මුල් පාඩම",
                ),
            ]
        )
        db.flush()
        owner_id, other_id, lesson_id = owner.id, other.id, lesson.id
    actor = User(id=owner_id)
    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: actor)
    monkeypatch.setitem(
        app.dependency_overrides, utc_now, lambda: datetime(2026, 12, 21, tzinfo=UTC)
    )
    client = TestClient(app)
    path = f"/readiness/{subject_id}"
    assert subject_id in client.get("/readiness").json()
    diagnostic = client.get(path).json()
    assert diagnostic["result"] is None and len(diagnostic["items"]) == 6
    assert set(diagnostic["items"][0]) == {"stem", "choices"}
    answers = [item.correct for topic in BANK["science"] for item in topic.items]
    answers[0] = (answers[0] + 1) % 4
    assert client.post(path, json={"version": 0, "answers": answers}).status_code == 409
    bad = [*answers[:-1], True]
    assert client.post(path, json={"version": VERSION, "answers": bad}).status_code == 422
    result = client.post(path, json={"version": VERSION, "answers": answers}).json()
    assert result["correct"] == 5 and result["total"] == 6
    assert result["week"][0]["href"] == f"/subjects/science/lessons/{lesson_id}"
    assert result["week"][-1]["href"] == "/subjects/science/papers"
    assert client.get(path).json()["result"] == result
    assert client.put(
        "/study-plan",
        json={
            "exam_date": "2027-02-01",
            "subject_ids": [subject_id],
            "weekdays": [0, 2, 4],
            "daily_minutes": 40,
            "timezone": "Asia/Colombo",
        },
    ).is_success
    schedule = client.post("/study-plan/schedule").json()
    reading = next(task for task in schedule["tasks"] if task["key"] == f"lesson-{lesson_id}")
    assert reading["reason"] == "readiness" and reading["scheduled_for"] == "2026-12-21"
    actor = User(id=other_id)
    assert client.get(path).json()["result"] is None
