from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.main import app
from app.models import Document, Subject, User
from app.routers.auth import textbook_file
from app.routers.study import study_service
from app.services.auth import (
    COOKIE,
    HASHER,
    SESSION_COOKIES,
    AuthSettings,
    access_subject,
    access_token,
    auth_engine,
    auth_settings,
)
from app.services.study import StudyService
from app.teacher_account import main as create_teacher
from evals.smoke import FakeLLM, SyntheticSearch


def local_settings() -> AuthSettings:
    return AuthSettings(auth_jwt_secret="test-secret-" * 4, auth_daily_limit=1)


def test_signed_token_and_pdf_paths(tmp_path: Path) -> None:
    settings = local_settings()
    token = access_token(User(id=12), settings)
    assert access_subject(token, settings) == 12
    with pytest.raises(HTTPException) as rejected:
        access_subject(token + "invalid", settings)
    assert rejected.value.status_code == 401
    folder = tmp_path / "Science"
    folder.mkdir()
    source = folder / "synthetic.pdf"
    source.write_bytes(b"%PDF-1.7")
    assert textbook_file(tmp_path, "science", "Science/synthetic.pdf") == source
    with pytest.raises(HTTPException):
        textbook_file(tmp_path, "science", "Science/../private.pdf")


@pytest.mark.integration
def test_teacher_and_operator_sessions_are_separate_from_student_access(
    postgres_engine: Engine, migration_config: Config, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "0025")
    operator = {"email": "operator@example.com", "password": "Dedicated operator fixture"}
    student = {"email": "student@example.com", "password": "Original student fixture"}
    teacher = {"email": "teacher@example.com", "password": "Original teacher fixture"}
    with Session(postgres_engine) as db, db.begin():
        db.add(User(email=operator["email"], password_hash=HASHER.hash(operator["password"]),
                    role="admin"))
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")

    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    monkeypatch.setitem(app.dependency_overrides, auth_settings, local_settings)
    monkeypatch.setattr("app.teacher_account.getpass", lambda _: teacher["password"])
    monkeypatch.setattr("app.teacher_account.auth_engine", lambda: postgres_engine)
    assert create_teacher([teacher["email"], "--language", "si"]) == 0

    with TestClient(app) as client:
        assert client.post("/auth/register", json={**student, "role": "teacher"}).status_code == 422
        assert client.post("/auth/register", json=student).status_code == 201
        assert client.post("/auth/teacher/login", json=student).status_code == 401
        assert client.post("/auth/login", json=teacher).status_code == 401
        assert client.post("/auth/admin/login", json=teacher).status_code == 401
        assert client.post("/auth/teacher/login", json=operator).status_code == 401

        signed_teacher = client.post("/auth/teacher/login", json=teacher)
        assert signed_teacher.status_code == 200
        assert signed_teacher.json()["account"]["preferred_language"] == "si"
        teacher_token = {"Authorization": "Bearer " + signed_teacher.json()["access_token"]}
        assert client.get("/auth/teacher/me", headers=teacher_token).json()["role"] == "teacher"
        assert client.get("/admin/documents", headers=teacher_token).status_code == 403
        assert client.get("/auth/admin/me", headers=teacher_token).status_code == 403
        assert client.post("/auth/admin/login", json=operator).json()["account"]["role"] == "admin"

        teacher_cookie = SESSION_COOKIES["teacher"]
        admin_cookie = SESSION_COOKIES["admin"]
        original_teacher = client.cookies.get(teacher_cookie)
        original_admin = client.cookies.get(admin_cookie)
        assert original_teacher and original_admin and client.cookies.get(COOKIE)
        with TestClient(app, cookies={COOKIE: original_admin}) as wrong_portal:
            assert wrong_portal.post("/auth/refresh").status_code == 401
            assert wrong_portal.post("/auth/logout").status_code == 204
        assert client.post("/auth/admin/refresh").json()["account"]["role"] == "admin"
        assert client.post("/auth/teacher/refresh").json()["account"]["role"] == "teacher"
        assert client.cookies.get(teacher_cookie) != original_teacher
        with TestClient(app, cookies={teacher_cookie: original_teacher}) as old_portal:
            assert old_portal.post("/auth/teacher/refresh").status_code == 401
        assert client.post("/auth/teacher/logout").status_code == 204
        assert client.post("/auth/teacher/refresh").status_code == 401
        assert client.post("/auth/admin/refresh").status_code == 200
        assert client.post("/auth/refresh").json()["account"]["role"] == "student"


@pytest.mark.integration
def test_registration_refresh_roles_and_request_limit(
    postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    app.dependency_overrides.update(
        {
            auth_engine: lambda: postgres_engine,
            auth_settings: local_settings,
            study_service: lambda: StudyService(SyntheticSearch([]), FakeLLM()),
        }
    )
    credentials = {"email": "fixture@example.com", "password": "Original-only-password"}
    try:
        with TestClient(app) as client:
            assert client.get("/subjects").status_code == 401
            register = client.post(
                "/auth/register", json={**credentials, "preferred_language": "si"}
            )
            assert register.status_code == 201
            assert register.json()["account"]["role"] == "student"
            assert "HttpOnly" in register.headers["set-cookie"]
            first = client.cookies.get(COOKIE)
            signed = {"Authorization": "Bearer " + register.json()["access_token"]}
            assert client.get("/subjects", headers=signed).json()[0]["name_si"] == "ඉතිහාසය"
            assert client.get("/admin/documents", headers=signed).status_code == 403
            refreshed = client.post("/auth/refresh")
            assert refreshed.status_code == 200 and client.cookies.get(COOKIE) != first
            with TestClient(app, cookies={COOKIE: first}) as replay:
                assert replay.post("/auth/refresh").status_code == 401
            payload = {"question": "Original fixture query?", "model": "local"}
            assert client.post("/ask", headers=signed, json=payload).status_code == 200
            assert client.post("/ask", headers=signed, json=payload).status_code == 429
            assert client.post("/auth/logout").status_code == 204
            assert client.post("/auth/refresh").status_code == 401
            assert client.post("/auth/login", json=credentials).status_code == 200
    finally:
        for dependency in (auth_engine, auth_settings, study_service):
            del app.dependency_overrides[dependency]


@pytest.mark.integration
def test_library_serves_registered_books_and_papers_to_signed_in_students(
    postgres_engine: Engine,
    migration_config: Config,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "Science"
    folder.mkdir()
    kinds = {
        "පෙළපොත": "textbook",
        "2025_paper": "paper",
        "2025_answer": "scheme",
        "missing": "paper",
        "reviewed": "paper",
        "unreviewed": "paper",
        "quarantined": "paper",
    }
    with Session(postgres_engine) as db, db.begin():
        science = db.scalar(select(Subject.id).where(Subject.slug == "science"))
        ids = {}
        for title, kind in kinds.items():
            filename = f"{title}.pdf"
            if title != "missing":
                (folder / filename).write_bytes(b"%PDF-1.7\nOriginal fixture")
            row = Document(
                subject_id=science,
                type=kind,
                path=f"Science/{filename}",
                status={
                    "reviewed": "pending",
                    "unreviewed": "pending",
                    "quarantined": "needs_review",
                }.get(title, "extracted"),
                library_ready=title in {"reviewed", "quarantined", "2025_answer"},
                sha256="a" * 64,
                language="si",
            )
            db.add(row)
            db.flush()
            ids[kind, title] = row.id
    book = ids["textbook", "පෙළපොත"]
    paper = ids["paper", "2025_paper"]
    scheme = ids["scheme", "2025_answer"]
    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    monkeypatch.setitem(app.dependency_overrides, auth_settings, local_settings)
    with TestClient(app) as client:
        assert client.get("/library").status_code == 401
        assert client.get(f"/documents/{paper}/pdf").status_code == 401
        registration = client.post(
            "/auth/register",
            json={
                "email": "library-student@example.com",
                "password": "LibraryFixture2026",
            },
        )
        headers = {"Authorization": "Bearer " + registration.json()["access_token"]}
        catalog = client.get("/library", headers=headers).json()
        assert {item["id"] for item in catalog} == {book, paper, ids["paper", "reviewed"]}
        assert next(item["title"] for item in catalog if item["id"] == book) == "පෙළපොත"
        assert all("path" not in item for item in catalog)
        response = client.get(f"/documents/{paper}/pdf", headers={**headers, "Range": "bytes=0-7"})
        assert response.status_code == 206 and response.content == b"%PDF-1.7"
        assert client.get(f"/documents/{scheme}/pdf", headers=headers).status_code == 404
