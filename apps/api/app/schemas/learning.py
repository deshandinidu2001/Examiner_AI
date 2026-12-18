from datetime import datetime
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints


def nfc(text: str) -> str:
    return normalize("NFC", text)


Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180),
    AfterValidator(nfc),
]
Paragraph = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    AfterValidator(nfc),
]


class PageReference(BaseModel):
    pdf_page: int = Field(gt=0)
    printed_page: Label | None = None
    label: Label


class LessonSection(BaseModel):
    title: Label
    paragraphs: list[Paragraph] = Field(min_length=1, max_length=20)
    figure: PageReference | None = None


NoteVariant = Literal["short", "medium", "detailed"]


class LessonContent(BaseModel):
    sections: list[LessonSection] = Field(min_length=1, max_length=20)
    key_theory: list[Paragraph] = Field(default_factory=list, max_length=12)
    notes: dict[NoteVariant, Annotated[list[Paragraph], Field(min_length=1, max_length=12)]] = (
        Field(default_factory=dict)
    )
    examples: list[LessonSection] = Field(default_factory=list, max_length=10)
    references: list[PageReference] = Field(min_length=1, max_length=20)


class LessonCard(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_id: int
    grade: Literal[10, 11]
    chapter: str
    position: int
    language: Literal["si", "en", "mixed"]
    title: str
    description: str


class LessonDetail(LessonCard):
    content: LessonContent
    mcqs: int = 0
    written: int = 0


class SaveNote(BaseModel):
    saved: bool


class SavedNote(LessonCard):
    variant: NoteVariant


class ReadingChange(BaseModel):
    complete: bool = False


class CheckRecord(BaseModel):
    session_id: int
    submitted_at: datetime
    score: float
    total: float
    needs_review: bool


class LessonProgress(BaseModel):
    reading: Literal["new", "in_progress", "completed"]
    checks: list[CheckRecord]
