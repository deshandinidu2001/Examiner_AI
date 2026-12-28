from datetime import datetime
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, PositiveInt, StringConstraints

from app.schemas.exam import PaperRegion


def nfc(text: str) -> str:
    return normalize("NFC", text)


Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=180),
    AfterValidator(nfc),
]
Paragraph = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    AfterValidator(nfc),
]


class PageReference(BaseModel):
    pdf_page: int = Field(gt=0)
    printed_page: Label | None = None
    label: Label
    region: PaperRegion | None = None


class LessonSection(BaseModel):
    title: Label
    paragraphs: list[Paragraph] = Field(min_length=1, max_length=20)
    figure: PageReference | None = None


NoteVariant = Literal["short", "medium", "detailed"]


class StudyBlock(BaseModel):
    page: PositiveInt
    paragraphs: list[Paragraph]
    title: Label
    figure: PageReference | None = None


class ReaderText(BaseModel):
    kind: Literal["heading", "paragraph", "list_item"]
    text: Annotated[str, StringConstraints(min_length=1, max_length=24000), AfterValidator(nfc)]


class ReaderAsset(BaseModel):
    kind: Literal["figure", "table"]
    region: PaperRegion
    caption: Label | None = None
    rows: list[list[Annotated[str, AfterValidator(nfc)]]] | None = None


class ReaderPage(BaseModel):
    page: PositiveInt
    title: Label | None = None
    printed_page: Label | None = None
    ocr: bool = False
    needs_review: bool = False
    items: list[Annotated[ReaderText | ReaderAsset, Field(discriminator="kind")]]


class LessonContent(BaseModel):
    version: PositiveInt = 1
    blocks: list[StudyBlock] = Field(default_factory=list, max_length=120)
    reading_pages: list[PositiveInt] = Field(default_factory=list, max_length=80)
    reader: list[ReaderPage] = Field(default_factory=list, max_length=80)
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
    sample: bool = False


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


class LessonDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: PositiveInt
    grade: Literal[10, 11]
    chapter: Label
    position: PositiveInt = 1
    language: Literal["si", "en", "mixed"]
    title: Label
    description: Paragraph
    content: LessonContent
    sample: bool = False
    question_ids: list[PositiveInt] = Field(default_factory=list, max_length=50)


class EditorialLesson(LessonDraft):
    mcq_count: int = 0
    id: int
    published: bool


class Publication(BaseModel):
    published: bool
