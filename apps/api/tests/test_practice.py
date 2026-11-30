from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.exam.engine import start_exam
from app.models import Document, Question, RubricPoint, Subject, TextbookChunk, User
from app.schemas.exam import Setup
from app.services.practice import (
    DraftRejected,
    GenerationInput,
    QuestionCheck,
    SourcePassage,
    draft_question,
    generate_question,
)

TEXT = "ශ්‍රී ලංකාවේ වැසි ජලය පිරිසිදු බඳුනක ගබඩා කළ හැකිය."
ANSWER = "වැසි ජලය පිරිසිදු බඳුනක ගබඩා කළ හැකිය."
STEM = "වැසි ජලය ගබඩා කළ හැකි ක්‍රමයක් සඳහන් කරන්න."


class FakeLLM:
    def __init__(self, answer: str = ANSWER) -> None:
        self.answer = answer

    def request(self, system, data, schema, *, max_output):
        if schema is QuestionCheck:
            return schema(valid=True)
        assert "verbatim" in system
        return schema.model_validate(
            {
                "stem": STEM,
                "model_answer": self.answer,
                "rubric": [
                    {"criterion": "ගබඩා ක්‍රමය සඳහන් කරයි.", "evidence": self.answer, "marks": 2}
                ],
            }
        )


def test_generated_answer_and_rubric_must_appear_in_the_passage() -> None:
    source = SourcePassage(1, 2, "a" * 64, 5, "Original textbook fixture", TEXT)
    output = draft_question(FakeLLM(), source, "si")
    assert output.model_answer == ANSWER
    with pytest.raises(DraftRejected):
        draft_question(FakeLLM("Fabricated facts cannot be accepted."), source, "si")
    with pytest.raises(DraftRejected):
        draft_question(FakeLLM(), source, "en")

    class MismatchedQuestion(FakeLLM):
        def request(self, system, data, schema, *, max_output):
            if schema is QuestionCheck:
                return schema(valid=False)
            return super().request(system, data, schema, max_output=max_output)

    with pytest.raises(DraftRejected, match="marking rubric"):
        draft_question(MismatchedQuestion(), source, "si")


@pytest.mark.integration
def test_generated_question_records_provenance_and_can_start_practice(
    postgres_engine: Engine, migration_config: Config
) -> None:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    with Session(postgres_engine) as session, session.begin():
        subject_id = session.scalar(select(Subject.id).where(Subject.slug == "science"))
        textbook = Document(
            subject_id=subject_id,
            path="Synthetic textbook.pdf",
            type="textbook",
            status="extracted",
            sha256="a" * 64,
        )
        user = User(email="author@example.org", password_hash="unused")
        session.add_all([textbook, user])
        session.flush()
        chunk = TextbookChunk(
            document_id=textbook.id,
            book="Original textbook fixture",
            language="si",
            text=TEXT,
            pdf_page=5,
            position=1,
            source_sha256=textbook.sha256,
        )
        session.add(chunk)
        session.flush()
        chunk_id, document_id, user_id = chunk.id, textbook.id, user.id

    request = GenerationInput(subject_id=subject_id)
    generated = generate_question(postgres_engine, request, FakeLLM())
    assert generated.language == "si"
    assert generated.pdf_page == 5 and generated.document_id == document_id
    assert generate_question(postgres_engine, request, FakeLLM()) == generated
    with Session(postgres_engine) as session, session.begin():
        row = session.get(Question, generated.question_id)
        assert row.reference_chunk_id == chunk_id and row.model_answer == ANSWER
        assert (
            session.scalar(select(RubricPoint.marks).where(RubricPoint.question_id == row.id)) == 2
        )
        exam = start_exam(
            session,
            user_id,
            Setup(
                mode="essay",
                source="lecture",
                subject_id=subject_id,
                lecture_topic="වැසි ජලය",
                generated_question_id=generated.question_id,
            ),
            datetime.now(UTC),
        )
        assert [(q.id, q.source) for q in exam.public_view(datetime.now(UTC)).questions] == [
            (generated.question_id, "generated")
        ]
