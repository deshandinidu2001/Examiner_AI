from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

StaffPortal = Literal["teacher", "admin"]
AccountRole = Literal["student", "teacher", "admin"]


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    password: str = Field(min_length=10, max_length=128)
    preferred_language: Literal["en", "si"] = "en"


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: EmailStr
    preferred_language: Literal["en", "si"]
    role: AccountRole


class SessionToken(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    account: Account


class SubjectInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    name_en: str
    name_si: str


class DocumentInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    subject_id: int
    type: str | None
    year: int | None
    status: str


class LibraryDocument(BaseModel):
    id: int
    subject_id: int
    kind: Literal["textbook", "paper"]
    title: str
    year: int | None
    language: Literal["si", "en", "mixed"] | None
