import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Subject, User
from app.services.auth import AuthSettings, access_token, auth_engine, auth_settings


@pytest.fixture
def tuition_fixture(postgres_engine: Engine, migration_config: Config, monkeypatch):
    with postgres_engine.connect() as conn:
        migration_config.attributes["connection"] = conn
        command.upgrade(migration_config, "head")
    settings = AuthSettings(auth_jwt_secret="tuition-fixture-secret-" * 2)
    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    monkeypatch.setitem(app.dependency_overrides, auth_settings, lambda: settings)
    with Session(postgres_engine) as db, db.begin():
        subjects = db.scalars(select(Subject).where(Subject.slug == "science"))
        subject = subjects.one().id
        tokens = []
        for i, role in enumerate(("teacher", "student", "teacher", "student")):
            user = User(email=f"tuition{i}@example.com", password_hash="unused", role=role)
            db.add(user)
            db.flush()
            tokens.append({"Authorization": "Bearer " + access_token(user, settings)})
    return subject, tokens


@pytest.mark.integration
def test_class_code_rotates_and_members_only_see_their_classes(tuition_fixture) -> None:
    subject, (teacher, student, stranger, other) = tuition_fixture
    with TestClient(app) as client:
        created = client.post("/tuition/classes", headers=teacher,
                              json={"title": "විද්‍යා පන්තිය", "subject_id": subject})
        assert created.status_code == 201
        room = created.json()
        path = f"/tuition/classes/{room['id']}"
        original = room["join_code"]
        assert client.put(
            path + "/code", headers=stranger, json={"enabled": True},
        ).status_code == 404
        assert client.post(
            "/tuition/join", headers=teacher, json={"code": original},
        ).status_code == 403
        for code in (original.lower(), original):
            joined = client.post("/tuition/join", headers=student, json={"code": code}).json()
            assert joined["join_code"] is None and joined["members"] == 1
            assert joined["title"] == "විද්‍යා පන්තිය"
        assert client.get("/tuition/classes", headers=other).json() == []
        rotated = client.put(path + "/code", headers=teacher, json={"enabled": True}).json()
        assert rotated["join_code"] != original
        assert client.post(
            "/tuition/join", headers=other, json={"code": original},
        ).status_code == 404
        assert client.post(path + "/leave", headers=student).status_code == 204
        assert client.get("/tuition/classes", headers=student).json() == []
