from datetime import UTC, datetime, timedelta
from functools import cache
from hashlib import sha256
from secrets import token_urlsafe
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.config import DatabaseSettings
from app.models import DailyUsage, RefreshToken, User
from app.schemas.auth import AccountRole

COOKIE = "examiner_refresh"
SESSION_COOKIES = {
    "student": COOKIE,
    "teacher": "examiner_teacher_refresh",
    "admin": "examiner_admin_refresh",
}
ISSUER = "examiner-ai"
AUDIENCE = "examiner-api"
HASHER = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    auth_jwt_secret: SecretStr
    auth_access_minutes: int = Field(default=15, ge=1, le=60)
    auth_refresh_days: int = Field(default=7, ge=1, le=30)
    auth_daily_limit: int = Field(default=40, ge=1, le=1000)
    auth_secure_cookie: bool = False

    @field_validator("auth_jwt_secret")
    @classmethod
    def long_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("Configure a signing secret of at least 32 bytes.")
        return value


@cache
def auth_settings() -> AuthSettings:
    try:
        return AuthSettings()
    except ValidationError as exc:
        raise HTTPException(503, "Account settings are unavailable.") from exc


@cache
def auth_engine() -> Engine:
    try:
        return create_engine(DatabaseSettings().url(), hide_parameters=True)
    except ValidationError as exc:
        raise HTTPException(503, "Account storage is unavailable.") from exc


def unauthenticated() -> HTTPException:
    return HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


@cache
def dummy_hash() -> str:
    return HASHER.hash(token_urlsafe())


def access_token(account: User, settings: AuthSettings) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(account.id),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=settings.auth_access_minutes),
            "token_use": "access",
        },
        settings.auth_jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def access_subject(token: str, settings: AuthSettings) -> int:
    try:
        claims = jwt.decode(
            token,
            settings.auth_jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "exp", "iat", "iss", "aud", "token_use"]},
        )
        user_id = int(claims["sub"])
        if claims["token_use"] != "access" or user_id <= 0:
            raise ValueError
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise unauthenticated() from exc
    return user_id


def digest(raw: str) -> str:
    return sha256(raw.encode("utf-8")).hexdigest()


def portal_access(user: User, portal: AccountRole) -> bool:
    # Existing operators can use the old workspace until the new console replaces it.
    return user.role == portal or (portal == "student" and user.role == "admin")


def issue_refresh(
    session: Session, user: User, settings: AuthSettings, portal: AccountRole,
) -> str:
    raw = token_urlsafe(48)
    session.add(
        RefreshToken(
            digest=digest(raw),
            user_id=user.id,
            portal=portal,
            expires_at=datetime.now(UTC) + timedelta(days=settings.auth_refresh_days),
        )
    )
    return raw


def rotate_refresh(
    session: Session, raw: str, settings: AuthSettings, portal: AccountRole,
) -> tuple[User, str]:
    record = session.scalar(
        select(RefreshToken).where(
            RefreshToken.digest == digest(raw), RefreshToken.portal == portal,
        ).with_for_update()
    )
    if record is None or record.expires_at <= datetime.now(UTC):
        raise unauthenticated()
    user = session.get(User, record.user_id)
    if user is None or not portal_access(user, portal):
        raise unauthenticated()
    session.delete(record)
    return user, issue_refresh(session, user, settings, portal)


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    engine: Annotated[Engine, Depends(auth_engine)],
    settings: Annotated[AuthSettings, Depends(auth_settings)],
) -> User:
    if credentials is None:
        raise unauthenticated()
    user_id = access_subject(credentials.credentials, settings)
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None:
            raise unauthenticated()
        return user


def administrator(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access is required.")
    return user


def consume_usage(
    user: Annotated[User, Depends(current_user)],
    engine: Annotated[Engine, Depends(auth_engine)],
    settings: Annotated[AuthSettings, Depends(auth_settings)],
) -> User:
    request = (
        insert(DailyUsage)
        .values(
            user_id=user.id,
            day=datetime.now(UTC).date(),
            requests=1,
        )
        .on_conflict_do_update(
            index_elements=[DailyUsage.user_id, DailyUsage.day],
            set_={"requests": DailyUsage.requests + 1},
            where=DailyUsage.requests < settings.auth_daily_limit,
        )
        .returning(DailyUsage.requests)
    )
    with engine.begin() as connection:
        if connection.scalar(request) is None:
            raise HTTPException(429, "Your daily study request limit has been reached.")
    return user
