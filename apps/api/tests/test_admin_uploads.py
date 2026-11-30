from pathlib import Path

import pymupdf
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.main import app
from app.models import User
from app.routers.auth import pdf_file
from app.services.auth import AuthSettings, access_token, auth_engine, auth_settings


@pytest.mark.integration
def test_admin_creates_subject_and_uploads_private_pdf_idempotently(
    postgres_engine: Engine, migration_config: Config, tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    settings = AuthSettings(auth_jwt_secret="synthetic-test-" * 4)
    with Session(postgres_engine) as db, db.begin():
        admin = User(email="admin@example.com", password_hash="unused", role="admin")
        student = User(email="student@example.com", password_hash="unused", role="student")
        db.add_all([admin, student])
        db.flush()
        admin_headers = {"Authorization": "Bearer " + access_token(admin, settings)}
        student_headers = {"Authorization": "Bearer " + access_token(student, settings)}
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(app.dependency_overrides, auth_engine, lambda: postgres_engine)
    monkeypatch.setitem(app.dependency_overrides, auth_settings, lambda: settings)
    payload = {"slug": "sample-subject", "name_en": "Sample", "name_si": "ආදර්ශ විෂය"}
    with pymupdf.open() as book:
        book.new_page().insert_text((72, 72), "Original study fixture")
        pdf = book.tobytes()
    with TestClient(app) as client:
        rejected = client.post("/admin/subjects", headers=student_headers, json=payload)
        assert rejected.status_code == 403
        subject = client.post("/admin/subjects", headers=admin_headers, json=payload)
        assert subject.status_code == 201
        assert subject.json()["name_si"] == "ආදර්ශ විෂය"
        options = {
            "data": {"subject_id": str(subject.json()["id"]), "kind": "paper", "year": "2025"},
            "files": {"file": ("../paper.pdf", pdf, "application/pdf")},
        }
        first = client.post("/admin/uploads", headers=admin_headers, **options)
        assert first.status_code == 201
        retry = client.post("/admin/uploads", headers=admin_headers, **options)
        assert retry.json()["id"] == first.json()["id"]
        assert client.get("/admin/uploads", headers=student_headers).status_code == 403
        assert client.get("/library", headers=student_headers).json() == []
    uploaded, = tmp_path.glob("data/uploads/sample-subject/*/*.pdf")
    relative = uploaded.relative_to(tmp_path).as_posix()
    assert pdf_file(tmp_path, "sample-subject", relative) == uploaded
