from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.ingest.essay import PART_PATTERN, ItemKey

Marks = Annotated[Decimal, Field(gt=0, le=999, decimal_places=2)]
Part = Literal[""] | Annotated[str, Field(pattern=PART_PATTERN, max_length=24)]


class PointCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=4000)
    marks: Marks


class EssayCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    number: PositiveInt
    part: Part = ""
    source_pdf_page: PositiveInt
    stem: str = Field(min_length=1, max_length=14000)
    marks: Marks
    rubric: list[PointCorrection] = Field(default_factory=list)

    @property
    def key(self) -> ItemKey:
        return self.number, self.part


class EssayPaperCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheme_document_id: PositiveInt | None = None
    paper_pages: list[PositiveInt] = Field(default_factory=list)
    scheme_pages: list[PositiveInt] = Field(default_factory=list)
    paper_transcripts: dict[PositiveInt, Annotated[str, Field(min_length=1)]] = Field(
        default_factory=dict
    )
    paper_numbers: dict[PositiveInt, list[PositiveInt]] = Field(default_factory=dict)
    scheme_numbers: dict[PositiveInt, list[PositiveInt]] = Field(default_factory=dict)
    parts: list[EssayCorrection] = Field(default_factory=list)
    expected_questions: int = Field(default=9, ge=1, le=99)
    duration_minutes: PositiveInt = 180
    total_marks: Marks | None = None

    @model_validator(mode="after")
    def validate_scope(self) -> "EssayPaperCorrection":
        for pages, numbers in (
            (self.paper_pages, self.paper_numbers),
            (self.scheme_pages, self.scheme_numbers),
        ):
            if len(pages) != len(set(pages)) or not numbers.keys() <= set(pages):
                raise ValueError("Declare each verified source page once.")
            if any(
                number > self.expected_questions for block in numbers.values() for number in block
            ):
                raise ValueError("A number rule refers to a question outside the paper.")
        keys = {part.key for part in self.parts}
        if len(keys) != len(self.parts):
            raise ValueError("Each corrected question part must have a unique key.")
        if any(number > self.expected_questions for number, _ in keys):
            raise ValueError("A corrected question is outside the paper.")
        if any(part.source_pdf_page not in self.paper_pages for part in self.parts):
            raise ValueError("A corrected question must refer to a declared PDF page.")
        if not self.paper_transcripts.keys() <= set(self.paper_pages):
            raise ValueError("A transcript must refer to a declared PDF page.")
        return self
