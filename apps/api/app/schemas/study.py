from typing import Literal
from unicodedata import normalize
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator

from app.llm.gemini import ModelChoice

Language = Literal["si", "en", "mixed"]


class StudyModelOption(BaseModel):
    id: ModelChoice
    name: str
    available: bool


class StudyModels(BaseModel):
    default: ModelChoice
    models: list[StudyModelOption]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=900)
    subject: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,79}$")
    topic_id: int | None = Field(default=None, gt=0)
    lesson_id: int | None = Field(default=None, gt=0)
    _lesson_scope: tuple[int, str, str] | None = PrivateAttr(default=None)
    conversation_id: UUID | None = None
    language: Literal["en", "si"] | None = None
    model: ModelChoice | None = None

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        return normalize("NFC", value)


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    chunk_id: int = Field(gt=0)
    quote: str = Field(min_length=8, max_length=700)


class GroundedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    answer: str | None = Field(max_length=5000)
    evidence: list[Evidence] = Field(max_length=5)


class Citation(BaseModel):
    chunk_id: int
    document_id: int
    book: str
    chapter: str | None
    section: str | None
    pdf_page: int
    printed_page: str | None
    quote: str


class StudyAnswer(BaseModel):
    answer: str
    language: Language
    citations: list[Citation]
    refused: bool
