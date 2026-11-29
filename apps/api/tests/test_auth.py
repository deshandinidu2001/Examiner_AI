from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.main import app
from app.models import User
from app.routers.auth import textbook_file
from app.routers.study import study_service
from app.services.auth import (
    COOKIE,
    AuthSettings,
    access_subject,
    access_token,
    auth_engine,
    auth_settings,
)
from app.services.study import StudyService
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
            payload = {"question": "Original fixture query?"}
            assert client.post("/ask", headers=signed, json=payload).status_code == 200
            assert client.post("/ask", headers=signed, json=payload).status_code == 429
            assert client.post("/auth/logout").status_code == 204
            assert client.post("/auth/refresh").status_code == 401
            assert client.post("/auth/login", json=credentials).status_code == 200
    finally:
        for dependency in (auth_engine, auth_settings, study_service):
            del app.dependency_overrides[dependency]
