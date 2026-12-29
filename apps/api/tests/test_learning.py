from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import fitz
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import (
    Document,
    DocumentPage,
    Lesson,
    McqOption,
    Question,
    RubricPoint,
    Subject,
    TextbookChunk,
    User,
)
from app.routers.exam import scheduler, utc_now
from app.services.auth import auth_engine, current_user


def test_catalogue_hides_drafts_stale_sources_and_other_subjects(
    postgres_engine, migration_config, monkeypatch
):
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as db, db.begin():
        subjects = {row.slug: row.id for row in db.scalars(select(Subject))}
        document = Document(
            subject_id=subjects["science"],
            type="textbook",
            status="extracted",
            path="fixture.pdf",
            sha256="a" * 64,
        )
        db.add(document)
        db.flush()
        db.add(
            TextbookChunk(
                document_id=document.id,
                book="Grade 10 Science",
                chapter="1",
                pdf_page=1,
                position=1,
                language="si",
                text="ජලය",
                source_sha256=document.sha256,
            )
        )
        content = {
            "sections": [{"title": "ජලය", "paragraphs": ["ජලය ද්‍රවයකි."]}],
            "references": [{"pdf_page": 1, "label": "ජලය"}],
        }
        variants = [(True, document.sha256), (False, document.sha256), (True, "b" * 64)]
        rows = [
            Lesson(
                document_id=document.id,
                source_sha256=checksum,
                grade=10,
                chapter="1",
                language="si",
                title="ජලය",
                description="ජලයේ ගුණ",
                content=content,
                published=published,
            )
            for published, checksum in variants
        ]
        db.add_all(rows)
        db.flush()
        ids = [lesson.id for lesson in rows]
    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    client = TestClient(app)
    query = {"subject_id": subjects["science"]}
    assert client.get("/lessons", params=query).status_code == 401
    monkeypatch.setitem(app.dependency_overrides, current_user, lambda: User(id=1))
    assert [item["id"] for item in client.get("/lessons", params=query).json()] == ids[:1]
    assert client.get(f"/lessons/{ids[0]}", params=query).json()["content"]["sections"] == [
        {**content["sections"][0], "figure": None}
    ]
    for lesson_id in ids[1:]:
        assert client.get(f"/lessons/{lesson_id}", params=query).status_code == 404
    assert (
        client.get(f"/lessons/{ids[0]}", params={"subject_id": subjects["history"]}).status_code
        == 404
    )


def test_reviewed_lesson_to_daily_weekly_and_rescheduling(
    postgres_engine, migration_config, monkeypatch, tmp_path
):
    source = tmp_path / "book.pdf"
    with fitz.open() as pdf:
        pdf.new_page(width=400, height=400)
        pdf.save(source)
    digest = sha256(source.read_bytes()).hexdigest()
    monkeypatch.setattr("app.routers.learning.textbook_file", lambda *_: source)
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as db, db.begin():
        subject = db.scalar(select(Subject.id).where(Subject.slug == "science"))
        book = Document(
            subject_id=subject,
            type="textbook",
            status="extracted",
            path="Synthetic book.pdf",
            sha256=digest,
        )
        users = [
            User(email=f"{name}@example.org", password_hash="unused", role=role)
            for name, role in [("owner", "student"), ("other", "student"), ("editor", "admin")]
        ]
        mcq = Question(
            subject_id=subject,
            number=1,
            type="mcq",
            marks=1,
            language="si",
            source="generated",
            text="ජලය උතුරන්නේ කුමන උෂ්ණත්වයේ ද?",
        )
        essay = Question(
            subject_id=subject,
            number=2,
            type="structured",
            marks=2,
            language="si",
            source="generated",
            text="ජලය උතුරන ආකාරය විස්තර කරන්න.",
            model_answer="තාපය ලබා දෙන විට ජලය උතුරයි.",
        )
        db.add_all([book, mcq, essay, *users])
        db.flush()
        db.add_all(
            [
                DocumentPage(
                    document_id=book.id,
                    page_number=1,
                    source_sha256=book.sha256,
                    extraction_profile="fixture",
                    text="ජලය",
                    method="embedded",
                    quality_score=1,
                ),
                TextbookChunk(
                    document_id=book.id,
                    book="Grade 10 Science",
                    chapter="1",
                    pdf_page=1,
                    position=1,
                    language="si",
                    text="ජලය",
                    source_sha256=book.sha256,
                ),
                RubricPoint(question_id=essay.id, position=1, text="තාපය ලබා දීම", marks=2),
            ]
        )
        correct = McqOption(
            question_id=mcq.id, position=1, label="A", text="100 °C", is_correct=True
        )
        wrong = McqOption(question_id=mcq.id, position=2, label="B", text="0 °C", is_correct=False)
        db.add_all([correct, wrong])
        db.flush()
        book_id, mcq_id, essay_id, correct_id, wrong_id = (
            book.id,
            mcq.id,
            essay.id,
            correct.id,
            wrong.id,
        )
        actors = [User(id=actor.id, role=actor.role) for actor in users]

    actor = actors[0]
    time = datetime(2026, 12, 14, 5, tzinfo=UTC)

    async def no_queue(*_):
        return None

    for dependency, override in [
        (auth_engine, lambda: postgres_engine),
        (current_user, lambda: actor),
        (utc_now, lambda: time),
        (scheduler, lambda: no_queue),
    ]:
        monkeypatch.setitem(app.dependency_overrides, dependency, override)
    client = TestClient(app)

    data = {
        "document_id": book_id,
        "grade": 10,
        "chapter": "1",
        "position": 1,
        "language": "si",
        "title": "ජලය",
        "description": "ජලයේ ගුණ",
        "sample": True,
        "content": {
            "sections": [
                {
                    "title": "ජලය",
                    "paragraphs": ["ජලය ද්‍රවයකි."],
                    "figure": {
                        "label": "රූපය",
                        "pdf_page": 1,
                        "region": {"left": 250, "top": 250, "right": 750, "bottom": 500},
                    },
                }
            ],
            "references": [{"pdf_page": 1, "label": "ජලය"}],
            "notes": {"short": ["ජලය ද්‍රවයකි."]},
            "key_theory": ["ජලය"],
            "reader": [
                {
                    "page": 1,
                    "items": [
                        {"kind": "heading", "text": "ජලය"},
                        {
                            "kind": "figure",
                            "region": {"left": 250, "top": 250, "right": 750, "bottom": 500},
                        },
                    ],
                }
            ],
        },
        "question_ids": [mcq_id, essay_id],
    }
    assert client.post("/admin/lessons", json=data).status_code == 403
    actor = actors[2]
    invalid = {
        **data,
        "content": {**data["content"], "references": [{"pdf_page": 99, "label": "X"}]},
    }
    assert client.post("/admin/lessons", json=invalid).status_code == 422
    draft = client.post("/admin/lessons", json=data)
    assert draft.status_code == 201, draft.text
    key = draft.json()["id"]
    path = f"/lessons/{key}"
    args = {"subject_id": subject}
    assert client.get(path, params=args).status_code == 404
    assert (
        client.put(f"/admin/lessons/{key}/publication", json={"published": True}).status_code == 200
    )
    actor = actors[0]
    lesson = client.get(path, params=args).json()
    assert [lesson["mcqs"], lesson["written"], lesson["sample"]] == [1, 1, True]
    assert lesson["content"]["reader"][0]["items"][0]["text"] == "ජලය"
    figure_path = path + "/figure/sections/0"
    figure = client.get(figure_path)
    assert figure.is_success, figure.text
    with fitz.open(stream=figure.content, filetype="png") as png:
        assert png[0].rect.width == png[0].rect.height * 2
    original = client.get(path + "/figure/notes/1/1")
    assert original.content == figure.content
    whole = client.get(path + "/figure/page/1")
    assert whole.is_success
    with fitz.open(stream=whole.content, filetype="png") as page:
        assert page[0].rect.width == page[0].rect.height == 900
    assert client.get(path + "/figure/page/2").status_code == 404
    assert client.get(path + "/figure/notes/1/0").status_code == 404
    assert client.get(path + "/figure/notes/2/1").status_code == 404
    assert client.put(path + "/notes/short", json={"saved": True}).status_code == 200
    assert client.put(path + "/notes/short", json={"saved": True}).status_code == 200
    assert len(client.get("/lessons/saved", params=args).json()) == 1
    assert client.put(path + "/progress", json={"complete": True}).status_code == 200
    assert client.get(path + "/progress").json() == {"reading": "completed", "checks": []}

    preferred = {
        "exam_date": "2026-12-28",
        "subject_ids": [subject],
        "weekdays": [0, 1, 2, 3, 4],
        "daily_minutes": 45,
    }
    assert client.put("/study-plan", json=preferred).status_code == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.map(client.post, [path + "/quick-check"] * 2)
    assert one.status_code == two.status_code == 201, (one.text, two.text)
    attempt = one.json()["id"]
    assert two.json()["id"] == attempt
    started = one
    assert "is_correct" not in started.text and "rubric" not in started.text
    assert client.put(
        f"/sessions/{attempt}/answers/{mcq_id}", json={"option_id": wrong_id}
    ).is_success
    answer = {"answer_text": "thapaya laba dena wita jalaya uthurayi"}
    assert client.put(f"/sessions/{attempt}/answers/{essay_id}", json=answer).is_success
    result = client.post(f"/sessions/{attempt}/submit")
    assert result.is_success, result.text
    assert result.json()["questions"][0]["accepted"] == [1]
    assert result.json()["questions"][1]["self_review"]
    assert client.get(path + "/progress").json()["checks"][0]["needs_review"]
    assert client.post("/study-plan/daily").status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        schedule, retry = pool.map(client.post, ["/study-plan/schedule"] * 2)
    assert schedule.is_success, schedule.text
    assert retry.json() == schedule.json()
    assert {row["kind"] for row in schedule.json()["tasks"]} >= {"daily", "weekly"}
    daily = client.get("/study-plan/daily").json()
    assert [(item["id"], item["due_on"]) for item in daily] == [(mcq_id, "2026-12-15")]
    assert daily[0]["note_path"].endswith(f"/{key}")
    time += timedelta(days=1)
    started = client.post("/study-plan/daily")
    assert started.status_code == 201, started.text
    revision = started.json()["id"]
    assert client.put(
        f"/sessions/{revision}/answers/{mcq_id}", json={"option_id": correct_id}
    ).is_success
    assert client.post(f"/sessions/{revision}/submit").is_success
    assert client.get("/study-plan/daily").json()[0]["due_on"] == "2026-12-18"
    weekly = client.get("/study-plan/weekly").json()
    assert (weekly["mcqs"], weekly["written"]) == (1, 1)
    weekly_key = next(task["key"] for task in schedule.json()["tasks"] if task["kind"] == "weekly")
    assert client.put("/study-plan/tasks/" + weekly_key).is_success
    mixed = client.post("/study-plan/weekly")
    assert mixed.status_code == 201, mixed.text
    session = mixed.json()["id"]
    assert client.put(
        f"/sessions/{session}/answers/{mcq_id}", json={"option_id": wrong_id}
    ).is_success
    reviewed = client.post(f"/sessions/{session}/submit")
    assert reviewed.is_success, reviewed.text
    assert float(reviewed.json()["questions"][0]["previous_awarded"]) == 1
    assert client.get("/study-plan/daily").json()[0]["due_on"] == "2026-12-16"
    assert client.put("/study-plan", json={**preferred, "exam_date": "2026-12-18"}).is_success
    updated = client.post("/study-plan/schedule").json()
    assert any(task["completed_at"] for task in updated["tasks"] if task["key"] == weekly_key)
    assert (
        client.get(f"/sessions/{attempt}/result").json()["attempt_id"]
        == result.json()["attempt_id"]
    )

    actor = actors[1]
    assert client.get("/study-plan").json() is None
    assert client.get("/lessons/saved", params=args).json() == []
    assert client.get(path + "/progress").json()["reading"] == "new"
    assert client.get(f"/sessions/{attempt}/result").status_code == 404
