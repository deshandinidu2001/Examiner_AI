from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Document, Lesson, Subject, TextbookChunk, User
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
            subject_id=subjects["science"], type="textbook", status="extracted",
            path="fixture.pdf", sha256="a" * 64,
        )
        db.add(document)
        db.flush()
        db.add(TextbookChunk(
            document_id=document.id, book="Grade 10 Science", chapter="1", pdf_page=1,
            position=1, language="si", text="ජලය", source_sha256=document.sha256,
        ))
        content = {
            "sections": [{"title": "ජලය", "paragraphs": ["ජලය ද්‍රවයකි."]}],
            "references": [{"pdf_page": 1, "label": "ජලය"}],
        }
        variants = [(True, document.sha256), (False, document.sha256), (True, "b" * 64)]
        rows = [
            Lesson(
                document_id=document.id, source_sha256=checksum, grade=10, chapter="1",
                language="si", title="ජලය", description="ජලයේ ගුණ", content=content,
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
    assert client.get(
        f"/lessons/{ids[0]}", params={"subject_id": subjects["history"]}
    ).status_code == 404
