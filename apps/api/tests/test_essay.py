from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.ingest.essay import numbered_blocks, parse_items, parse_points
from app.ingest.essay_corrections import EssayPaperCorrection
from app.ingest.parse_essay import build_essays, plan_essay
from app.ingest.parse_sources import Source
from app.ingest.topics import Chapter, classify, terms
from app.models import Document, DocumentPage, Paper, Question, RubricPoint, Subject, TextbookChunk

SI_PROMPT = "ශ්\u200dරී ලංකාවේ වැසි ජලය රැස් කිරීමේ වාසි සඳහන් කරන්න."
PAPER = f"1. (i) {SI_PROMPT} (ලකුණු 03 යි)\n(ii) Explain sedimentation. (2 marks)"
SCHEME = (
    "1. (i)\n- නිවසේ පැල සඳහා ජලය ගබඩා කරයි (ලකුණු 2)\n"
    "- පානීය ජලයට ඇති ඉල්ලුම අඩු කරයි (ලකුණු 1)\n"
    "(ii)\n- Particles settle to the bottom. (1 mark)"
)


def test_numbered_parts_keep_marks_language_and_continuation_page() -> None:
    first, second = PAPER.splitlines()
    blocks = numbered_blocks({5: first, 6: second}, 1, {5: [1], 6: []})
    items = parse_items(blocks[1][0])
    assert items[1, "i"].text == SI_PROMPT
    assert (items[1, "i"].page, items[1, "i"].marks) == (5, Decimal(3))
    assert (items[1, "ii"].page, items[1, "ii"].marks) == (6, Decimal(2))


def test_whole_question_total_is_not_assigned_to_last_subpart() -> None:
    blocks = numbered_blocks(
        {5: "1. (A) (i) Define a mixture.\n(ii) Give an example. (10 marks)"}, 1, {}
    )
    items = parse_items(blocks[1][0])
    assert set(items) == {(1, "")}
    assert items[1, ""].marks == 10


def test_rubric_ignores_reprinted_question_and_reports_a_mismatch() -> None:
    paper = Source(1, 1, "history", 2025, "paper", "a" * 64, "si")
    scheme = Source(2, 1, "history", 2025, "scheme", "b" * 64, "si")
    settings = EssayPaperCorrection(
        expected_questions=1, total_marks=Decimal(5), paper_pages=[1], scheme_pages=[1]
    )
    plan = plan_essay(paper, scheme, {1: PAPER}, {1: SCHEME}, settings)
    assert plan.issue((1, "i")) == "balanced"
    assert plan.issue((1, "ii")) == "mark mismatch" and plan.status == "partial"
    copied = numbered_blocks({1: PAPER}, 1, {})[1][0]
    assert not parse_points(copied)


def test_topic_fallback_can_choose_only_a_same_subject_shortlisted_id() -> None:
    class FakeLLM:
        def __init__(self, topic: int) -> None:
            self.topic = topic

        def choose(self, question: str, chapters: list[Chapter]) -> int:
            assert question == SI_PROMPT
            assert len(chapters) == 2
            return self.topic

    rain, soil = "Rainwater storage", "Soil erosion"
    chapters = [
        Chapter(2, rain, terms(rain), terms(rain)),
        Chapter(3, soil, terms(soil), terms(soil)),
    ]
    assert classify(SI_PROMPT, chapters, FakeLLM(99)) == (None, None)
    assert classify(SI_PROMPT, chapters, FakeLLM(2)) == (2, 0.65)


@pytest.mark.integration
def test_essay_import_preserves_ids_and_applies_rubric_corrections(
    tmp_path: Path, postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as session, session.begin():
        subject = session.scalar(select(Subject.id).where(Subject.slug == "history"))
        docs = {}
        for kind, checksum in (("paper", "a"), ("scheme", "b"), ("textbook", "c")):
            doc = Document(
                subject_id=subject,
                path=f"synthetic-{kind}.pdf",
                type=kind,
                year=2025,
                sha256=checksum * 64,
                status="extracted",
            )
            session.add(doc)
            session.flush()
            docs[kind] = doc
        for kind, body in (("paper", PAPER), ("scheme", SCHEME)):
            doc = docs[kind]
            session.add(
                DocumentPage(
                    document_id=doc.id,
                    page_number=1,
                    text=body,
                    method="embedded",
                    language="mixed",
                    quality_score=1,
                    source_sha256=doc.sha256,
                    extraction_profile="synthetic",
                )
            )
        for page in (1, 2):
            session.add(
                TextbookChunk(
                    document_id=docs["textbook"].id,
                    book="Synthetic book",
                    language="si",
                    chapter="2",
                    section="2.1 වැසි ජලය රැස් කිරීම",
                    pdf_page=page,
                    position=1,
                    source_sha256=docs["textbook"].sha256,
                    text=SI_PROMPT,
                )
            )
        document_id = docs["paper"].id

    config_path = tmp_path / "data/corrections.yaml"
    config_path.parent.mkdir()
    settings = {"expected_questions": 1, "paper_pages": [1], "scheme_pages": [1], "total_marks": 5}
    config = {"essay_papers": {document_id: settings}}
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert build_essays(tmp_path, postgres_engine)[0].status == "partial"
    with Session(postgres_engine) as session:
        first, second = session.scalars(select(Question).order_by(Question.id)).all()
        assert first.topic_id and first.topic_confidence == 0.9
        assert session.scalars(select(RubricPoint.question_id)).all() == [first.id, first.id]
        second_id = second.id

    settings["parts"] = [
        {
            "number": 1,
            "part": "ii",
            "source_pdf_page": 1,
            "marks": 2,
            "stem": "Explain sedimentation.",
            "rubric": [{"text": "Describe particles settling to the bottom.", "marks": 2}],
        }
    ]
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    assert build_essays(tmp_path, postgres_engine)[0].status == "ready"
    with Session(postgres_engine) as session:
        assert session.scalar(select(Paper.parse_status)) == "ready"
        assert session.scalar(select(Question.id).where(Question.part == "ii")) == second_id
        assert (
            session.scalar(select(RubricPoint.marks).where(RubricPoint.question_id == second_id))
            == 2
        )

    output = tmp_path / "docs/parse-review-essay-history.md"
    previous = output.read_bytes()
    assert SI_PROMPT.encode() not in previous and b"sedimentation" not in previous
    assert build_essays(tmp_path, postgres_engine)[0].status == "ready"
    assert output.read_bytes() == previous
