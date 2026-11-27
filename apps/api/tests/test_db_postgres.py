from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unicodedata import normalize

import numpy as np
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Attempt,
    Base,
    Document,
    ExamSession,
    Grade,
    LlmUsage,
    McqOption,
    Paper,
    Question,
    RubricPoint,
    SessionAnswer,
    Subject,
    TextbookChunk,
    Topic,
    User,
)
from app.models.content import EMBEDDING_DIMENSIONS

pytestmark = pytest.mark.integration


@pytest.fixture
def migrated_engine(postgres_engine: Engine, migration_config: Config) -> Engine:
    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
    return postgres_engine


def test_fresh_database_upgrade_and_downgrade(
    postgres_engine: Engine, migration_config: Config
) -> None:
    assert inspect(postgres_engine).get_table_names() == []

    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
        command.upgrade(migration_config, "head")
        command.check(migration_config)

    assert set(inspect(postgres_engine).get_table_names()) == {
        *Base.metadata.tables.keys(),
        "alembic_version",
    }
    with postgres_engine.connect() as connection:
        assert connection.scalar(text("SHOW server_encoding")) == "UTF8"
        installed_vector_version = connection.scalar(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        )
        assert installed_vector_version
        seeds = connection.execute(
            select(Subject.slug, Subject.name_en, Subject.name_si).order_by(Subject.slug)
        ).all()
        assert seeds == [("history", "History", "ඉතිහාසය"), ("science", "Science", "විද්‍යාව")]
        indexes = dict(
            connection.execute(
                text(
                    "SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'textbook_chunks'"
                )
            )
            .tuples()
            .all()
        )
        assert (
            "USING hnsw (embedding vector_cosine_ops)"
            in indexes["ix_textbook_chunks_embedding_hnsw"]
        )
        assert "USING gin (tsv)" in indexes["ix_textbook_chunks_tsv_gin"]

    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.downgrade(migration_config, "base")
    assert inspect(postgres_engine).get_table_names() == ["alembic_version"]

    with postgres_engine.connect() as connection:
        migration_config.attributes["connection"] = connection
        command.upgrade(migration_config, "head")
        assert connection.scalar(select(func.count()).select_from(Subject)) == 2


def test_sinhala_text_round_trip_with_grade_and_fake_embedding(migrated_engine: Engine) -> None:
    sinhala = normalize("NFC", "ශ්\u200dරී ලංකාවේ ජල සම්පත්")
    excerpt = f"{sinhala} water"
    embedding = np.zeros(EMBEDDING_DIMENSIONS, dtype=np.float32)
    embedding[0] = 1
    started = datetime(2026, 1, 1, tzinfo=UTC)
    marks = Decimal("2.50")

    with Session(migrated_engine, expire_on_commit=False) as db:
        subject_id = db.scalar(select(Subject.id).where(Subject.slug == "history"))
        book = Document(
            subject_id=subject_id,
            type="textbook",
            language="mixed",
            path="sample_data/schema/book.pdf",
            sha256="a" * 64,
        )
        source = Document(
            subject_id=subject_id,
            type="paper",
            language="si",
            year=2025,
            path="sample_data/schema/paper.pdf",
            sha256="b" * 64,
        )
        topic = Topic(subject_id=subject_id, slug="water", language="si", name=sinhala)
        user = User(
            email="schema@example.test", password_hash="synthetic-hash", preferred_language="si"
        )
        db.add_all([book, source, topic, user])
        db.flush()
        paper = Paper(
            subject_id=subject_id,
            document_id=source.id,
            year=2025,
            type="essay",
            duration_minutes=30,
            total_marks=marks,
        )
        chunk = TextbookChunk(
            document_id=book.id,
            book=sinhala,
            chapter=sinhala,
            pdf_page=1,
            printed_page="iv",
            position=1,
            language="mixed",
            text=excerpt,
            embedding=embedding,
        )
        db.add_all([paper, chunk])
        db.flush()
        question = Question(
            subject_id=subject_id,
            topic_id=topic.id,
            paper_id=paper.id,
            number=1,
            type="essay",
            marks=marks,
            language="si",
            text=sinhala,
        )
        exam = ExamSession(
            user_id=user.id,
            paper_id=paper.id,
            timer_mode="per_question",
            per_question_seconds=120,
            on_expiry="warn_only",
            started_at=started,
            deadline_at=started + timedelta(minutes=30),
        )
        db.add_all([question, exam])
        db.flush()
        point = RubricPoint(question_id=question.id, position=1, text=sinhala, marks=marks)
        answer = SessionAnswer(
            session_id=exam.id,
            question_id=question.id,
            position=1,
            answer_text=sinhala,
            question_started_at=started,
            question_deadline_at=started + timedelta(seconds=120),
        )
        attempt = Attempt(session_id=exam.id, earned_marks=marks, possible_marks=marks)
        db.add_all([point, answer, attempt])
        db.flush()
        grade = Grade(
            attempt_id=attempt.id,
            session_answer_id=answer.id,
            awarded_marks=marks,
            possible_marks=marks,
            feedback={"evidence": sinhala},
        )
        usage = LlmUsage(
            user_id=user.id,
            provider="fake",
            model="test",
            operation="grade",
            input_tokens=5,
            output_tokens=2,
        )
        db.add_all([grade, usage])
        db.commit()

    with Session(migrated_engine) as db:
        saved = db.get(TextbookChunk, chunk.id)
        assert saved is not None
        assert saved.text == excerpt
        assert "\u200d" in saved.text
        assert saved.printed_page == "iv"
        assert np.array_equal(saved.embedding, embedding)
        distance = db.scalar(select(TextbookChunk.embedding.cosine_distance(embedding)))
        assert distance == pytest.approx(0)
        assert (
            db.scalar(
                select(TextbookChunk.id).where(
                    TextbookChunk.tsv.bool_op("@@")(
                        func.plainto_tsquery(text("'simple'::regconfig"), "water")
                    )
                )
            )
            == chunk.id
        )
        assert db.scalar(select(Question.text)) == sinhala
        assert db.scalar(select(SessionAnswer.answer_text)) == sinhala
        assert db.scalar(select(SessionAnswer.time_spent)) == 0
        assert db.scalar(select(Grade.feedback)) == {"evidence": sinhala}
        assert db.scalar(select(Grade.awarded_marks)) == marks
        assert db.scalar(select(LlmUsage.input_tokens)) == 5


def test_database_rejects_a_second_correct_mcq_option(migrated_engine: Engine) -> None:
    with Session(migrated_engine) as db:
        question = Question(
            subject_id=db.scalar(select(Subject.id).where(Subject.slug == "science")),
            number=1,
            type="mcq",
            marks=Decimal("1"),
            language="si",
            text="නිවැරදි පිළිතුර තෝරන්න.",
            source="generated",
        )
        db.add(question)
        db.flush()
        db.add(
            McqOption(question_id=question.id, position=1, label="අ", text="ජලය", is_correct=True)
        )
        db.flush()

        with pytest.raises(IntegrityError, match="uq_mcq_options_correct"), db.begin_nested():
            db.add(
                McqOption(
                    question_id=question.id, position=2, label="ආ", text="වාතය", is_correct=True
                )
            )
            db.flush()

        assert db.scalar(select(func.count()).select_from(McqOption)) == 1
