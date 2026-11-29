from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from fastapi.responses import FileResponse
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Document, RefreshToken, Subject, User
from app.schemas.auth import (
    Account,
    Credentials,
    DocumentInfo,
    Registration,
    SessionToken,
    SubjectInfo,
)
from app.services.auth import (
    COOKIE,
    HASHER,
    AuthSettings,
    access_token,
    administrator,
    auth_engine,
    auth_settings,
    current_user,
    digest,
    dummy_hash,
    issue_refresh,
    rotate_refresh,
    unauthenticated,
)

router = APIRouter()
EngineDependency = Annotated[Engine, Depends(auth_engine)]
SettingsDependency = Annotated[AuthSettings, Depends(auth_settings)]
AccountDependency = Annotated[User, Depends(current_user)]
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE, max_length=128)]


def signed_session(
    response: Response, user: User, refresh: str, settings: AuthSettings
) -> SessionToken:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        COOKIE,
        refresh,
        max_age=settings.auth_refresh_days * 86400,
        httponly=True,
        secure=settings.auth_secure_cookie,
        samesite="lax",
    )
    return SessionToken(
        access_token=access_token(user, settings),
        expires_in=settings.auth_access_minutes * 60,
        account=Account.model_validate(user),
    )


@router.post("/auth/register", status_code=201)
def register(
    form: Registration, response: Response, engine: EngineDependency, settings: SettingsDependency
) -> SessionToken:
    password_hash = HASHER.hash(form.password)
    try:
        with Session(engine) as session, session.begin():
            user = User(
                email=form.email.casefold(),
                password_hash=password_hash,
                preferred_language=form.preferred_language,
                role="student",
            )
            session.add(user)
            session.flush()
            return signed_session(response, user, issue_refresh(session, user, settings), settings)
    except IntegrityError as exc:
        raise HTTPException(409, "An account already uses that email address.") from exc


@router.post("/auth/login")
def login(
    form: Credentials, response: Response, engine: EngineDependency, settings: SettingsDependency
) -> SessionToken:
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(func.lower(User.email) == form.email.casefold()))
        verified = HASHER.verify(form.password, user.password_hash if user else dummy_hash())
        if not verified or user is None:
            raise unauthenticated()
        return signed_session(response, user, issue_refresh(session, user, settings), settings)


@router.post("/auth/refresh")
def refresh(
    response: Response,
    engine: EngineDependency,
    settings: SettingsDependency,
    cookie: RefreshCookie = None,
) -> SessionToken:
    if not cookie:
        raise unauthenticated()
    with Session(engine) as session, session.begin():
        user, rotated = rotate_refresh(session, cookie, settings)
        return signed_session(response, user, rotated, settings)


@router.post("/auth/logout", status_code=204, response_class=Response)
def logout(
    engine: EngineDependency, settings: SettingsDependency, cookie: RefreshCookie = None
) -> Response:
    if cookie:
        with Session(engine) as session, session.begin():
            stored = session.get(RefreshToken, digest(cookie))
            if stored:
                session.delete(stored)
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE, httponly=True, secure=settings.auth_secure_cookie, samesite="lax"
    )
    return response


@router.get("/auth/me")
def profile(user: AccountDependency) -> Account:
    return Account.model_validate(user)


@router.get("/subjects")
def subjects(engine: EngineDependency, user: AccountDependency) -> list[SubjectInfo]:
    with Session(engine) as session:
        return [
            SubjectInfo.model_validate(subject)
            for subject in session.scalars(select(Subject).order_by(Subject.name_en))
        ]


@router.get("/admin/documents")
def import_status(
    engine: EngineDependency,
    user: Annotated[User, Depends(administrator)],
) -> list[DocumentInfo]:
    with Session(engine) as session:
        rows = session.scalars(select(Document).order_by(Document.id).limit(100))
        return [DocumentInfo.model_validate(row) for row in rows]


def textbook_file(root: Path, subject: str, relative: str) -> Path:
    from app.services.demo import DEMO_PDF, SLUG, enabled

    path = Path(relative)
    missing = HTTPException(404, "The textbook PDF is unavailable.")
    if enabled() and subject == SLUG and path == DEMO_PDF:
        candidate = root / DEMO_PDF
        if candidate.resolve() == candidate and candidate.is_file():
            return candidate
        raise missing
    if path.is_absolute() or not path.parts or path.parts[0].casefold() != subject:
        raise missing
    subject_dir = (root / path.parts[0]).resolve()
    target = (root / path).resolve()
    if (
        subject_dir.parent != root
        or not target.is_relative_to(subject_dir)
        or target.suffix.casefold() != ".pdf"
        or not target.is_file()
    ):
        raise missing
    return target


@router.get("/documents/{document_id}/pdf", response_class=FileResponse)
def document_pdf(
    document_id: int, engine: EngineDependency, user: AccountDependency
) -> FileResponse:
    with Session(engine) as session:
        row = session.execute(
            select(Document.path, Subject.slug)
            .join_from(Document, Subject)
            .where(
                Document.id == document_id,
                Document.type == "textbook",
                Document.status == "extracted",
            )
        ).one_or_none()
    if row is None:
        raise HTTPException(404, "The textbook PDF is unavailable.")
    path = textbook_file(Path.cwd().resolve(), row.slug, row.path)
    return FileResponse(
        path, media_type="application/pdf", headers={"Cache-Control": "private, no-store"}
    )
