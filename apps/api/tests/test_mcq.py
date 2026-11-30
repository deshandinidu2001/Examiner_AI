from pathlib import Path

import pytest
import yaml
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.ingest.mcq import Choice, ParsedQuestion, parse_question, question_blocks, read_answer_key
from app.ingest.mcq_corrections import PaperCorrection, load_corrections
from app.ingest.page_text import score_text
from app.ingest.parse_mcq import Source, build_mcqs, plan_paper
from app.models import Document, DocumentPage, McqOption, Paper, Question, Subject

STEM = "ශ්\u200dරී ලංකාවේ ජලය ගැන සුදුසු ප්‍රකාශය කුමක් ද?"
LABELS = "අආඉඊ"
OPTIONS = ["වැසි ජලය", "මුහුදු ජලය", "ළිං ජලය", "ගඟේ ජලය"]
KEY = "Correct answers\n1 - 2\n2 - B\n3 - ඇ\n3 - A\n4 - 1/2"


@pytest.mark.parametrize(
    ("labels", "separator", "count"),
    [("ABCDE", "inline", 5), ("1234", "line", 4), (LABELS, "inline", 4)],
)
def test_parse_preserves_option_sequence_and_nfc(labels: str, separator: str, count: int) -> None:
    options = [*OPTIONS, "cafe\u0301"][:count]
    if separator == "line":
        listed = "\n".join(f"{label}. {text}" for label, text in zip(labels, options, strict=True))
    else:
        listed = " ".join(f"({label}) {text}" for label, text in zip(labels, options, strict=True))
    blocks = question_blocks({3: f"1. {STEM}\n{listed}\n2. Another item"}, 2, count)
    parsed = parse_question(blocks[1][0].body, count)
    assert parsed is not None
    assert blocks[1][0].page == 3
    assert parsed.stem == STEM
    assert [option.label for option in parsed.options] == list(labels)
    assert [option.text for option in parsed.options] == [*OPTIONS, "café"][:count]


def test_answer_key_requires_heading_and_omits_conflicts_and_multiple_answers() -> None:
    marked = "පිළිතුරෙහි අංකය\n1 - ආ\n2 - (B)\n3 - C\n4 - ALL"
    assert read_answer_key([KEY.partition("\n")[2]], 4) == {}
    assert read_answer_key([KEY, marked], 4) == {1: 2, 2: 2}


def test_answer_key_accepts_rows_that_consist_only_of_explicit_key_pairs() -> None:
    key = "Answer key\n1 - 4 | 3 - (B)\n2 - අ | 4 - C\n5 - 2 contains student instructions"
    assert read_answer_key([key], 5) == {1: 4, 2: 1, 3: 2, 4: 3}


def test_regex_rejects_missing_or_duplicate_choices() -> None:
    assert parse_question("Pick one (1) first (2) second (4) fourth", 4) is None
    assert parse_question("Pick one (1) first (2) second (3) third (4) first", 4) is None


class FakeLLM:
    def __init__(self, stem: str = STEM) -> None:
        self.calls = 0
        self.result = ParsedQuestion(
            stem=stem,
            options=[
                Choice(label=label, text=text) for label, text in zip(LABELS, OPTIONS, strict=True)
            ],
        )

    def parse(self, body: str, option_count: int) -> ParsedQuestion:
        self.calls += 1
        assert option_count == 4
        return self.result


def test_model_fallback_requires_every_labeled_option_and_separate_key() -> None:
    paper = Source(1, 1, "history", 2025, "paper", "a" * 64, "si")
    scheme = Source(2, 1, "history", 2025, "scheme", "b" * 64, "si")
    choices = " ".join(f"[{label}] {text}" for label, text in zip(LABELS, OPTIONS, strict=True))
    pages = {1: f"1. {STEM} {choices}\n2. {STEM} {choices}"}
    correction = PaperCorrection(expected_questions=2, answers={1: 3})
    model = FakeLLM()
    plan = plan_paper(paper, scheme, pages, {}, correction, model)
    assert model.calls == 1
    assert list(plan.questions) == [1]
    assert (plan.questions[1].correct, plan.questions[1].confidence) == (3, 0.65)

    fabricated = FakeLLM("A fabricated stem")
    assert not plan_paper(paper, scheme, pages, {}, correction, fabricated).questions
    missing_text = {1: pages[1].replace("[ආ]", "[ඉ]", 1)}
    assert not plan_paper(paper, scheme, missing_text, {}, correction, model).questions


def test_load_corrections_safely_and_check_ambiguity(tmp_path: Path) -> None:
    path = tmp_path / "data/corrections.yaml"
    assert not load_corrections(path).papers
    path.write_text("papers: {1: {expected_questions: 2, answers: {1: 2}, withhold: [1]}}")
    with pytest.raises(ValidationError, match="withheld"):
        load_corrections(path)
    path.write_text("!!python/object/apply:os.getcwd []")
    with pytest.raises(yaml.YAMLError):
        load_corrections(path)


def test_verified_pages_restore_unreadable_questions_with_reviewed_alternate_answers() -> None:
    paper = Source(1, 1, "history", 2025, "paper", "a" * 64, "si")
    scheme = Source(2, 1, "history", 2025, "scheme", "b" * 64, "si")
    pages = {1: "1. මුල් පිටුව (1) A (2) B (3) C (4) D", 2: ""}
    correction = PaperCorrection(
        expected_questions=2, answers={1: [2, 4], 2: 3}, verified_page_starts={1: 1, 2: 2},
    )
    plan = plan_paper(paper, scheme, pages, {}, correction, None)
    assert plan.status == "ready"
    assert [question.page for question in plan.questions.values()] == [1, 2]
    assert all(question.parsed is None for question in plan.questions.values())
    assert (plan.questions[1].correct, plan.questions[1].alternates) == (2, (4,))


@pytest.mark.integration
def test_import_rerun_updates_key_and_respects_local_transcripts(
    tmp_path: Path, postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")

    choices = " ".join(f"({label}) {text}" for label, text in zip(LABELS, OPTIONS, strict=True))
    transcript = f"1. {STEM} {choices}\n2. Which water sample matches? {choices}"
    with Session(postgres_engine) as session, session.begin():
        subject = session.scalar(select(Subject.id).where(Subject.slug == "history"))
        paper_doc = Document(
            subject_id=subject,
            type="paper",
            year=2025,
            language="si",
            path="synthetic-paper.pdf",
            sha256="a" * 64,
            status="extracted",
        )
        scheme_doc = Document(
            subject_id=subject,
            type="scheme",
            year=2025,
            language="en",
            path="synthetic-scheme.pdf",
            sha256="b" * 64,
            status="extracted",
        )
        session.add_all([paper_doc, scheme_doc])
        session.flush()
        paper_id = paper_doc.id
        for doc, body in ((paper_doc, "OCR resulted in incomplete text"), (scheme_doc, KEY)):
            quality = score_text(body, "embedded")
            session.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=1,
                    text=body,
                    method=quality.method,
                    language=quality.language,
                    quality_score=quality.quality_score,
                    source_sha256=doc.sha256,
                    extraction_profile="synthetic profile",
                )
            )

    path = tmp_path / "data/corrections.yaml"
    load_corrections(path)
    settings = {
        "expected_questions": 2,
        "page_transcripts": {1: transcript},
        "withhold": [2],
    }
    path.write_text(yaml.safe_dump({"papers": {paper_id: settings}}), encoding="utf-8")
    assert build_mcqs(tmp_path, postgres_engine, None)[0].status == "partial"
    with Session(postgres_engine) as session:
        question = session.scalars(select(Question)).one()
        question_id = question.id
        assert question.raw_text and STEM in question.raw_text
        assert question.source_pdf_page == 1 and question.parse_confidence == 0.9
        assert session.scalar(select(McqOption.position).where(McqOption.is_correct)) == 2

    settings.update({"withhold": [], "answers": {1: 4}})
    path.write_text(yaml.safe_dump({"papers": {paper_id: settings}}), encoding="utf-8")
    assert build_mcqs(tmp_path, postgres_engine, None)[0].status == "ready"
    with Session(postgres_engine) as session:
        assert session.scalar(select(Paper.parse_status)) == "ready"
        assert session.scalar(select(Question.id).where(Question.number == 1)) == question_id
        assert session.scalars(
            select(McqOption.position).where(
                McqOption.question_id == question_id, McqOption.is_correct
            )
        ).all() == [4]

    report = tmp_path / "docs/parse-review-mcq-history.md"
    snapshot = report.read_bytes()
    assert STEM.encode() not in snapshot and OPTIONS[0].encode() not in snapshot
    assert build_mcqs(tmp_path, postgres_engine, None)[0].status == "ready"
    assert report.read_bytes() == snapshot
