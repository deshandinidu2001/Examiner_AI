from decimal import Decimal

from numpy import float32
from numpy.typing import NDArray
from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Float,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

EMBEDDING_DIMENSIONS = 1024
TEXT_LANGUAGE = "language IN ('si', 'en', 'mixed')"


class Subject(Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    name_en: Mapped[str] = mapped_column(Text)
    name_si: Mapped[str] = mapped_column(Text)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("type IN ('paper', 'scheme', 'textbook')", name="type"),
        CheckConstraint("type IS NOT NULL OR status = 'needs_review'", name="classified"),
        CheckConstraint("year BETWEEN 1 AND 9999", name="year"),
        CheckConstraint(TEXT_LANGUAGE, name="language"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256"),
        CheckConstraint(
            "status IN ('pending', 'needs_review', 'extracted', 'failed')", name="status"
        ),
        Index("ix_documents_subject_sha256", "subject_id", "sha256"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    type: Mapped[str | None] = mapped_column(String(8))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    language: Mapped[str | None] = mapped_column(String(5))
    path: Mapped[str] = mapped_column(Text, unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12), server_default="pending")


class Topic(Base):
    __tablename__ = "topics"
    __table_args__ = (
        UniqueConstraint("subject_id", "slug"),
        CheckConstraint(TEXT_LANGUAGE, name="language"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    slug: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(5))


class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = (
        CheckConstraint("year BETWEEN 1 AND 9999", name="year"),
        CheckConstraint("type IN ('mcq', 'essay')", name="type"),
        CheckConstraint("duration_minutes > 0", name="duration"),
        CheckConstraint("total_marks > 0", name="marks"),
        CheckConstraint("parse_status IN ('ready', 'partial')", name="parse_status"),
        CheckConstraint("expected_question_count > 0", name="expected_question_count"),
        Index("ix_papers_subject_year_type", "subject_id", "year", "type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    scheme_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    year: Mapped[int] = mapped_column(SmallInteger)
    type: Mapped[str] = mapped_column(String(5))
    duration_minutes: Mapped[int]
    total_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    parse_status: Mapped[str | None] = mapped_column(String(7))
    expected_question_count: Mapped[int | None]


class Question(Base):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("paper_id", "number", "part"),
        CheckConstraint("number > 0", name="number"),
        CheckConstraint("type IN ('mcq', 'structured', 'essay')", name="type"),
        CheckConstraint("marks > 0", name="marks"),
        CheckConstraint(TEXT_LANGUAGE, name="language"),
        CheckConstraint("source IN ('past_paper', 'generated')", name="source"),
        CheckConstraint("source <> 'past_paper' OR paper_id IS NOT NULL", name="paper_source"),
        CheckConstraint("parse_confidence BETWEEN 0 AND 1", name="parse_confidence"),
        CheckConstraint("topic_confidence BETWEEN 0 AND 1", name="topic_confidence"),
        CheckConstraint("source_pdf_page > 0", name="source_pdf_page"),
        Index("ix_questions_subject_topic", "subject_id", "topic_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("papers.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"))
    number: Mapped[int]
    part: Mapped[str] = mapped_column(String(24), server_default="")
    type: Mapped[str] = mapped_column(String(10))
    marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    language: Mapped[str] = mapped_column(String(5))
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(10), server_default="past_paper")
    raw_text: Mapped[str | None] = mapped_column(Text)
    parse_confidence: Mapped[float | None] = mapped_column(Float)
    topic_confidence: Mapped[float | None] = mapped_column(Float)
    source_pdf_page: Mapped[int | None]
    model_answer: Mapped[str | None] = mapped_column(Text)
    reference_chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("textbook_chunks.id", ondelete="SET NULL")
    )


class McqOption(Base):
    __tablename__ = "mcq_options"
    __table_args__ = (
        UniqueConstraint("question_id", "position", name="uq_mcq_options_question_position"),
        UniqueConstraint("question_id", "label", name="uq_mcq_options_question_label"),
        UniqueConstraint("question_id", "id", name="uq_mcq_options_question_id"),
        CheckConstraint("position > 0", name="position"),
        Index(
            "uq_mcq_options_correct",
            "question_id",
            unique=True,
            postgresql_where=text("is_correct"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    label: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean, server_default=false())


class RubricPoint(Base):
    __tablename__ = "rubric_points"
    __table_args__ = (
        UniqueConstraint("question_id", "position"),
        CheckConstraint("position > 0", name="position"),
        CheckConstraint("marks > 0", name="marks"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    text: Mapped[str] = mapped_column(Text)
    marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))


class TextbookChunk(Base):
    __tablename__ = "textbook_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "pdf_page", "position"),
        CheckConstraint("pdf_page > 0", name="pdf_page"),
        CheckConstraint("position > 0", name="position"),
        CheckConstraint(TEXT_LANGUAGE, name="language"),
        CheckConstraint("token_count > 0", name="token_count"),
        Index(
            "ix_textbook_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_textbook_chunks_tsv_gin", "tsv", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    book: Mapped[str] = mapped_column(Text)
    chapter: Mapped[str | None] = mapped_column(Text)
    section: Mapped[str | None] = mapped_column(Text)
    pdf_page: Mapped[int]
    printed_page: Mapped[str | None] = mapped_column(String(24))
    position: Mapped[int]
    language: Mapped[str] = mapped_column(String(5))
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int | None]
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    extraction_profile: Mapped[str | None] = mapped_column(String(120))
    embedding_profile: Mapped[str | None] = mapped_column(String(120))
    embedding: Mapped[NDArray[float32] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple'::regconfig, text)", persisted=True)
    )


class DocumentPage(Base):
    __tablename__ = "document_pages"
    __table_args__ = (
        CheckConstraint("page_number > 0", name="page_number"),
        CheckConstraint("method IN ('embedded', 'ocr')", name="method"),
        CheckConstraint(TEXT_LANGUAGE, name="language"),
        CheckConstraint("quality_score BETWEEN 0 AND 1", name="quality_score"),
    )

    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page_number: Mapped[int] = mapped_column(primary_key=True)
    source_sha256: Mapped[str] = mapped_column(String(64))
    extraction_profile: Mapped[str] = mapped_column(String(120))
    text: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(8))
    language: Mapped[str | None] = mapped_column(String(5))
    quality_score: Mapped[float] = mapped_column(Float)
