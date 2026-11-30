from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator

from app.ingest.essay_corrections import EssayPaperCorrection
from app.ingest.mcq import ParsedQuestion

OptionPosition = Annotated[int, Field(strict=True, ge=1, le=5)]


class CorrectedQuestion(ParsedQuestion):
    source_pdf_page: PositiveInt


class PaperCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheme_document_id: PositiveInt | None = None
    scheme_pdf_page: PositiveInt | None = None
    question_pages: list[PositiveInt] = Field(default_factory=list)
    verified_page_starts: dict[PositiveInt, PositiveInt] = Field(default_factory=dict)
    page_transcripts: dict[PositiveInt, Annotated[str, Field(min_length=1)]] = Field(
        default_factory=dict
    )
    expected_questions: int = Field(default=40, ge=1, le=99)
    option_count: Literal[4, 5] = 4
    duration_minutes: PositiveInt = 60
    answers: dict[PositiveInt, OptionPosition | list[OptionPosition]] = Field(default_factory=dict)
    withhold: set[PositiveInt] = Field(default_factory=set)
    questions: dict[PositiveInt, CorrectedQuestion] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_numbers_and_options(self) -> "PaperCorrection":
        numbers = set(self.answers) | set(self.questions) | self.withhold
        numbers.update(self.verified_page_starts)
        if any(number > self.expected_questions for number in numbers):
            raise ValueError("A correction references a question outside the paper.")
        if self.withhold.intersection(self.answers):
            raise ValueError("A question cannot both have a corrected answer and be withheld.")
        for value in self.answers.values():
            positions = [value] if isinstance(value, int) else value
            if not positions or len(set(positions)) != len(positions):
                raise ValueError("Accepted options must be nonempty and distinct.")
            if any(position > self.option_count for position in positions):
                raise ValueError("A corrected answer is outside the paper's options.")
        if self.verified_page_starts and min(self.verified_page_starts) != 1:
            raise ValueError("Verified page starts must include question 1.")
        if any(len(item.options) != self.option_count for item in self.questions.values()):
            raise ValueError("Corrected questions must use the paper's option count.")
        if len(set(self.question_pages)) != len(self.question_pages):
            raise ValueError("Question page numbers must be unique.")
        return self


class Corrections(BaseModel):
    model_config = ConfigDict(extra="forbid")
    papers: dict[PositiveInt, PaperCorrection] = Field(default_factory=dict)
    essay_papers: dict[PositiveInt, EssayPaperCorrection] = Field(default_factory=dict)
    topic_overrides: dict[PositiveInt, PositiveInt] = Field(default_factory=dict)


def load_corrections(path: Path) -> Corrections:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            stream.write("# Local MCQ corrections keyed by paper document ID.\npapers: {}\n")
    return Corrections.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
