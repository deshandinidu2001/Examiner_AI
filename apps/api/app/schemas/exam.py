from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from unicodedata import normalize

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator, model_validator

from app.schemas.booklet import Booklet

Mode = Literal["mcq", "essay", "full"]
Timer = Literal["total_only", "per_question"]
Expiry = Literal["lock_and_advance", "warn_only"]
ExamYear = Annotated[int, Field(ge=1900, le=2100)]


class Setup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Mode = "mcq"
    booklet: bool = False
    source: Literal["paper", "topic", "mixed", "lecture"] = "paper"
    paper_id: PositiveInt | None = None
    subject_id: PositiveInt | None = None
    topic_id: PositiveInt | None = None
    year: ExamYear | None = None
    retry_id: PositiveInt | None = None
    generated_ids: list[PositiveInt] | None = Field(None, min_length=1, max_length=20)
    chapter_id: PositiveInt | None = None
    years: set[ExamYear] | None = Field(default=None, min_length=1, max_length=201)
    question_source: Literal["past_paper", "generated"] | None = None
    generated_question_id: PositiveInt | None = None
    lecture_topic: str | None = Field(default=None, min_length=2, max_length=120)
    question_count: int | None = Field(default=None, ge=1, le=100)
    timer_mode: Timer = "total_only"
    total_seconds: int | None = Field(default=None, ge=15, le=86400)
    per_question_seconds: int | None = Field(default=None, ge=15, le=86400)
    on_expiry: Expiry | None = None

    @model_validator(mode="after")
    def consistent(self) -> "Setup":
        if self.booklet and (
            self.source != "paper" or self.mode == "mcq" or self.timer_mode != "total_only"
            or self.question_count or self.generated_question_id or self.question_source
        ):
            raise ValueError("Choose a complete essay or full paper with a total timer.")
        if self.source == "paper" and self.paper_id is None:
            raise ValueError("Select a paper.")
        if self.source != "paper" and not self.subject_id:
            raise ValueError("Select a subject for practice.")
        if self.source == "topic" and not self.topic_id:
            raise ValueError("Select a topic.")
        if self.retry_id and (self.mode!="mcq" or self.source!="mixed" or self.generated_ids):
            raise ValueError("Retry a single MCQ.")
        if self.generated_ids:
            if (self.source!="mixed" or self.mode!="mcq" or self.question_count
                or self.year or self.years or self.chapter_id or self.generated_question_id
                or len(set(self.generated_ids)) != len(self.generated_ids)):
                raise ValueError("Select one generated question set.")
        if self.chapter_id and (not self.years or self.topic_id):
            raise ValueError("Select one textbook chapter and paper years.")
        if self.years is not None:
            if self.source != "lecture" or self.mode != "mcq" or not (
                self.topic_id or self.chapter_id
            ):
                raise ValueError("Select a lecture topic for multiple-choice practice.")
            if (
                self.paper_id or self.year or self.lecture_topic or self.question_count
                or self.question_source or self.generated_question_id
            ):
                raise ValueError("Lecture practice uses all past-paper MCQs in the selected years.")
        elif self.source == "lecture" and not (self.lecture_topic or "").strip():
            raise ValueError("Enter a lecture topic.")
        if self.timer_mode == "total_only" and (self.per_question_seconds or self.on_expiry):
            raise ValueError("Per-question settings require the per-question timer.")
        return self


class SaveAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    option_id: PositiveInt | None = None
    answer_text: str | None = Field(default=None, max_length=24000)
    flagged: bool | None = None

    @field_validator("answer_text")
    @classmethod
    def normalize_text(cls, text: str | None) -> str | None:
        return normalize("NFC", text) if text is not None else None


class Advance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: PositiveInt | None = None


class OptionInfo(BaseModel):
    id: int
    position: PositiveInt
    label: str
    text: str


PageCoordinate = Annotated[int, Field(ge=0, le=1000)]


class PaperRegion(BaseModel):
    left: PageCoordinate
    top: PageCoordinate
    right: PageCoordinate
    bottom: PageCoordinate

    @model_validator(mode="after")
    def has_area(self) -> "PaperRegion":
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("A paper region needs positive width and height.")
        return self


class ExamQuestion(BaseModel):
    id: int
    number: int
    part: str
    position: int
    type: Literal["mcq", "structured", "essay"]
    source: Literal["past_paper", "generated"]
    text: str | None
    source_pdf_page: int | None = None
    source_document_id: int | None = None
    source_year: int | None = None
    source_regions: list[PaperRegion] | None = None
    transcription_html: str | None = None
    topic_name: str | None = None
    marks: Decimal
    options: list[OptionInfo]
    selected_option_id: int | None
    answer_text: str | None
    flagged: bool
    locked: bool
    question_deadline_at: datetime | None
    time_spent: int


class PaperHeading(BaseModel):
    document_id: int
    year: int
    expected_questions: int | None


class ResumableExam(BaseModel):
    id: int
    mode: Mode
    subject_id: int
    year: int | None
    remaining_seconds: int


class ExamView(BaseModel):
    booklet: Booklet | None = None
    id: int
    status: Literal["active", "submitted", "expired"]
    mode: Mode
    timer_mode: Timer
    on_expiry: Expiry | None
    current_position: int
    started_at: datetime
    deadline_at: datetime
    server_now: datetime
    question_warning: bool
    paper: PaperHeading | None = None
    questions: list[ExamQuestion]


class ResultItem(BaseModel):
    previous_awarded: Decimal | None = None
    self_review: list[str] = Field(default_factory=list)
    flagged: bool = False
    number: int | None = None
    year: int | None = None
    chosen: int | None = None
    accepted: list[int] = Field(default_factory=list)
    explanation: str | None = None
    reference: dict | None = None
    question_id: int
    position: int
    awarded: Decimal | None
    possible: Decimal
    selected_option_id: int | None
    correct_option_id: int | None
    correct_option_ids: list[int] = Field(default_factory=list)
    time_spent: int
    topic_id: int | None
    feedback: dict[str, object] | None = None


class TopicResult(BaseModel):
    topic_id: int
    awarded: Decimal
    possible: Decimal


class ExamResult(BaseModel):
    activity: str | None = None
    lesson_id: int | None = None
    subject_id: int | None = None
    slug: str | None = None
    subject_en: str | None = None
    subject_si: str | None = None
    mode: Mode | None = None
    year: int | None = None
    paper_id: int | None = None
    elapsed: int | None = None
    booklet: Booklet | None = None
    session_id: int
    attempt_id: int
    earned_marks: Decimal
    possible_marks: Decimal
    pending: bool
    questions: list[ResultItem]
    topics: list[TopicResult]


class PaperOption(BaseModel):
    booklet: bool = False
    whole_booklet: bool = False
    id: int
    document_id: int
    subject_id: int
    year: int
    type: Literal["mcq", "essay"]
    status: str | None
    duration_minutes: int
    available_questions: int


class TopicOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    available_questions: int | None = None


class LectureYear(BaseModel):
    year: int
    available_questions: int


class LectureTopic(BaseModel):
    id: int
    name: str
    paper_years: list[LectureYear]
