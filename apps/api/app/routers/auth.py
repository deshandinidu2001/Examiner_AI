from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy import Engine, Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Document, RefreshToken, Subject, User
from app.schemas.auth import (
    Account,
    AccountRole,
    Credentials,
    DocumentInfo,
    LibraryDocument,
    Registration,
    SessionToken,
    StaffPortal,
    SubjectInfo,
)
from app.services.auth import (
    COOKIE,
    HASHER,
    SESSION_COOKIES,
    AuthSettings,
    access_token,
    administrator,
    auth_engine,
    auth_settings,
    current_user,
    digest,
    dummy_hash,
    issue_refresh,
    portal_access,
    rotate_refresh,
    unauthenticated,
)

router = APIRouter()
EngineDependency = Annotated[Engine, Depends(auth_engine)]
SettingsDependency = Annotated[AuthSettings, Depends(auth_settings)]
AccountDependency = Annotated[User, Depends(current_user)]
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE, max_length=128)]


def signed_session(
    response: Response, user: User, refresh: str, settings: AuthSettings, portal: AccountRole,
) -> SessionToken:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        SESSION_COOKIES[portal],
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
            refresh = issue_refresh(session, user, settings, "student")
            return signed_session(response, user, refresh, settings, "student")
    except IntegrityError as exc:
        raise HTTPException(409, "An account already uses that email address.") from exc


@router.post("/auth/login")
def login(
    form: Credentials, response: Response, engine: EngineDependency, settings: SettingsDependency
) -> SessionToken:
    return sign_in(form, response, engine, settings, "student")


def sign_in(
    form: Credentials,
    response: Response,
    engine: Engine,
    settings: AuthSettings,
    portal: AccountRole,
) -> SessionToken:
    with Session(engine) as session, session.begin():
        user = session.scalar(select(User).where(func.lower(User.email) == form.email.casefold()))
        verified = HASHER.verify(form.password, user.password_hash if user else dummy_hash())
        if not verified or user is None or not portal_access(user, portal):
            raise unauthenticated()
        return signed_session(response, user, issue_refresh(session, user, settings, portal),
                              settings, portal)


@router.post("/auth/{portal}/login")
def staff_login(
    portal: StaffPortal,
    form: Credentials,
    response: Response,
    engine: EngineDependency,
    settings: SettingsDependency,
) -> SessionToken:
    return sign_in(form, response, engine, settings, portal)


@router.post("/auth/refresh")
def refresh(
    response: Response,
    engine: EngineDependency,
    settings: SettingsDependency,
    cookie: RefreshCookie = None,
) -> SessionToken:
    return refresh_session(response, engine, settings, cookie, "student")


def refresh_session(
    response: Response,
    engine: Engine,
    settings: AuthSettings,
    raw: str | None,
    portal: AccountRole,
) -> SessionToken:
    if not raw or len(raw) > 128:
        raise unauthenticated()
    with Session(engine) as session, session.begin():
        user, rotated = rotate_refresh(session, raw, settings, portal)
        return signed_session(response, user, rotated, settings, portal)


@router.post("/auth/{portal}/refresh")
def staff_refresh(
    portal: StaffPortal,
    request: Request,
    response: Response,
    engine: EngineDependency,
    settings: SettingsDependency,
) -> SessionToken:
    return refresh_session(response, engine, settings,
                           request.cookies.get(SESSION_COOKIES[portal]), portal)


@router.post("/auth/logout", status_code=204, response_class=Response)
def logout(
    engine: EngineDependency, settings: SettingsDependency, cookie: RefreshCookie = None
) -> Response:
    return end_session(engine, settings, cookie, "student")


def end_session(
    engine: Engine,
    settings: AuthSettings,
    raw: str | None,
    portal: AccountRole,
) -> Response:
    if raw and len(raw) <= 128:
        with Session(engine) as session, session.begin():
            stored = session.scalar(
                select(RefreshToken).where(
                    RefreshToken.digest == digest(raw), RefreshToken.portal == portal,
                ).with_for_update()
            )
            if stored:
                session.delete(stored)
    response = Response(status_code=204)
    response.delete_cookie(
        SESSION_COOKIES[portal], httponly=True, secure=settings.auth_secure_cookie, samesite="lax"
    )
    return response


@router.post("/auth/{portal}/logout", status_code=204, response_class=Response)
def staff_logout(
    portal: StaffPortal, request: Request, engine: EngineDependency, settings: SettingsDependency,
) -> Response:
    return end_session(engine, settings, request.cookies.get(SESSION_COOKIES[portal]), portal)


@router.get("/auth/{portal}/me")
def staff_profile(portal: StaffPortal, user: AccountDependency) -> Account:
    if user.role != portal:
        raise HTTPException(403, "This account does not have access to this workspace.")
    return Account.model_validate(user)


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


def pdf_file(root: Path, subject: str, relative: str) -> Path | None:
    from app.ingest.admin_uploads import upload_path
    from app.services.demo import DEMO_PDF, SLUG, enabled

    path = Path(relative)
    uploaded = upload_path(root, subject, path)
    if uploaded is not None:
        return uploaded if uploaded.is_file() else None
    if enabled() and subject == SLUG and path == DEMO_PDF:
        candidate = root / DEMO_PDF
        if candidate.resolve() == candidate and candidate.is_file():
            return candidate
        return None
    if path.is_absolute() or not path.parts or ".." in path.parts:
        return None
    if path.parts[0].casefold() != subject:
        return None
    subject_dir = (root / path.parts[0]).resolve()
    target = (root / path).resolve()
    if (
        subject_dir.parent != root
        or subject_dir.name.casefold() != subject
        or not target.is_relative_to(subject_dir)
        or target.suffix.casefold() != ".pdf"
        or not target.is_file()
    ):
        return None
    return target


def textbook_file(root: Path, subject: str, relative: str) -> Path:
    target = pdf_file(root, subject, relative)
    if target is None:
        raise HTTPException(404, "The document PDF is unavailable.")
    return target


def library_rows() -> Select[tuple[int, int, str | None, str, int | None, str | None, str]]:
    return (
        select(Document.id, Document.subject_id, Document.type, Document.path,
               Document.year, Document.language, Subject.slug)
        .join_from(Document, Subject)
        .where(
            Document.type.in_(("textbook", "paper")),
            Document.status != "needs_review",
            (Document.status == "extracted") | Document.library_ready,
        )
    )


@router.get("/library")
def library(engine: EngineDependency, user: AccountDependency) -> list[LibraryDocument]:
    root = Path.cwd().resolve()
    with Session(engine) as session:
        rows = session.execute(library_rows().order_by(
            Subject.name_en, Document.type.desc(), Document.year.desc().nulls_last(), Document.path,
        )).all()
    documents = []
    for row in rows:
        path = pdf_file(root, row.slug, row.path)
        if path is not None:
            documents.append(LibraryDocument(
                id=row.id, subject_id=row.subject_id, kind=row.type, title=path.stem,
                year=row.year, language=row.language,
            ))
    return documents


@router.get("/documents/{document_id}/pdf", response_class=FileResponse)
def document_pdf(
    document_id: int, engine: EngineDependency, user: AccountDependency
) -> FileResponse:
    with Session(engine) as session:
        row = session.execute(library_rows().where(Document.id == document_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "The document PDF is unavailable.")
    path = textbook_file(Path.cwd().resolve(), row.slug, row.path)
    return FileResponse(
        path, media_type="application/pdf", headers={"Cache-Control": "private, no-store"}
    )
