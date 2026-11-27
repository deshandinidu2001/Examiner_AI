"""Initial PostgreSQL schema and subject seed rows."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_si", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subjects")),
        sa.UniqueConstraint("slug", name=op.f("uq_subjects_slug")),
    )
    subjects = sa.table(
        "subjects",
        sa.column("slug", sa.String()),
        sa.column("name_en", sa.Text()),
        sa.column("name_si", sa.Text()),
    )
    op.bulk_insert(
        subjects,
        [
            {"slug": "history", "name_en": "History", "name_si": "ඉතිහාසය"},
            {"slug": "science", "name_en": "Science", "name_si": "විද්‍යාව"},
        ],
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("preferred_language", sa.String(length=2), server_default="en", nullable=False),
        sa.Column("role", sa.String(length=7), server_default="student", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "preferred_language IN ('si', 'en')", name=op.f("ck_users_preferred_language")
        ),
        sa.CheckConstraint("role IN ('student', 'admin')", name=op.f("ck_users_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=8), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("language", sa.String(length=5), nullable=True),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="pending", nullable=False),
        sa.CheckConstraint("language IN ('si', 'en', 'mixed')", name=op.f("ck_documents_language")),
        sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f("ck_documents_sha256")),
        sa.CheckConstraint(
            "status IN ('pending', 'needs_review', 'extracted', 'failed')",
            name=op.f("ck_documents_status"),
        ),
        sa.CheckConstraint(
            "type IN ('paper', 'scheme', 'textbook')", name=op.f("ck_documents_type")
        ),
        sa.CheckConstraint(
            "type IS NOT NULL OR status = 'needs_review'", name=op.f("ck_documents_classified")
        ),
        sa.CheckConstraint("year BETWEEN 1 AND 9999", name=op.f("ck_documents_year")),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name=op.f("fk_documents_subject_id_subjects")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint("path", name=op.f("uq_documents_path")),
    )
    op.create_index(
        "ix_documents_subject_sha256", "documents", ["subject_id", "sha256"], unique=False
    )
    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Numeric(precision=14, scale=8), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("cost_usd >= 0", name=op.f("ck_llm_usage_cost")),
        sa.CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0", name=op.f("ck_llm_usage_tokens")
        ),
        sa.CheckConstraint("latency_ms >= 0", name=op.f("ck_llm_usage_latency")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_llm_usage_user_id_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_usage")),
    )
    op.create_index(
        "ix_llm_usage_user_created_at", "llm_usage", ["user_id", "created_at"], unique=False
    )
    op.create_table(
        "topics",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.CheckConstraint("language IN ('si', 'en', 'mixed')", name=op.f("ck_topics_language")),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name=op.f("fk_topics_subject_id_subjects")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sa.UniqueConstraint("subject_id", "slug", name=op.f("uq_topics_subject_id")),
    )
    op.create_table(
        "papers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("scheme_document_id", sa.Integer(), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("type", sa.String(length=5), nullable=False),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("total_marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.CheckConstraint("type IN ('mcq', 'essay')", name=op.f("ck_papers_type")),
        sa.CheckConstraint("duration_minutes > 0", name=op.f("ck_papers_duration")),
        sa.CheckConstraint("total_marks > 0", name=op.f("ck_papers_marks")),
        sa.CheckConstraint("year BETWEEN 1 AND 9999", name=op.f("ck_papers_year")),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], name=op.f("fk_papers_document_id_documents")
        ),
        sa.ForeignKeyConstraint(
            ["scheme_document_id"],
            ["documents.id"],
            name=op.f("fk_papers_scheme_document_id_documents"),
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name=op.f("fk_papers_subject_id_subjects")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_papers")),
    )
    op.create_index(op.f("ix_papers_document_id"), "papers", ["document_id"], unique=False)
    op.create_index(
        "ix_papers_subject_year_type", "papers", ["subject_id", "year", "type"], unique=False
    )
    op.create_table(
        "textbook_chunks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("book", sa.Text(), nullable=False),
        sa.Column("chapter", sa.Text(), nullable=True),
        sa.Column("section", sa.Text(), nullable=True),
        sa.Column("pdf_page", sa.Integer(), nullable=False),
        sa.Column("printed_page", sa.String(length=24), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("embedding", Vector(1024), nullable=True),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple'::regconfig, text)", persisted=True),
            nullable=False,
        ),
        sa.CheckConstraint(
            "language IN ('si', 'en', 'mixed')", name=op.f("ck_textbook_chunks_language")
        ),
        sa.CheckConstraint("pdf_page > 0", name=op.f("ck_textbook_chunks_pdf_page")),
        sa.CheckConstraint("position > 0", name=op.f("ck_textbook_chunks_position")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_textbook_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_textbook_chunks")),
        sa.UniqueConstraint(
            "document_id", "pdf_page", "position", name=op.f("uq_textbook_chunks_document_id")
        ),
    )
    op.create_index(
        "ix_textbook_chunks_embedding_hnsw",
        "textbook_chunks",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    op.create_index(
        "ix_textbook_chunks_tsv_gin",
        "textbook_chunks",
        ["tsv"],
        unique=False,
        postgresql_using="gin",
    )
    op.create_table(
        "exam_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("paper_id", sa.Integer(), nullable=True),
        sa.Column("timer_mode", sa.String(length=12), server_default="total_only", nullable=False),
        sa.Column("per_question_seconds", sa.Integer(), nullable=True),
        sa.Column("on_expiry", sa.String(length=16), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=9), server_default="active", nullable=False),
        sa.CheckConstraint(
            "(timer_mode = 'total_only' AND per_question_seconds IS NULL AND on_expiry IS NULL)"
            " OR (timer_mode = 'per_question' AND per_question_seconds IS NOT NULL"
            " AND per_question_seconds > 0 AND on_expiry IS NOT NULL)",
            name=op.f("ck_exam_sessions_timer_configuration"),
        ),
        sa.CheckConstraint(
            "on_expiry IN ('lock_and_advance', 'warn_only')",
            name=op.f("ck_exam_sessions_on_expiry"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'submitted', 'expired')", name=op.f("ck_exam_sessions_status")
        ),
        sa.CheckConstraint("deadline_at > started_at", name=op.f("ck_exam_sessions_deadline")),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_exam_sessions_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_exam_sessions_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_exam_sessions")),
    )
    op.create_index(
        "ix_exam_sessions_status_deadline", "exam_sessions", ["status", "deadline_at"], unique=False
    )
    op.create_index(op.f("ix_exam_sessions_user_id"), "exam_sessions", ["user_id"], unique=False)
    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("paper_id", sa.Integer(), nullable=True),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("topic_id", sa.Integer(), nullable=True),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("part", sa.String(length=24), server_default="", nullable=False),
        sa.Column("type", sa.String(length=10), nullable=False),
        sa.Column("marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=10), server_default="past_paper", nullable=False),
        sa.CheckConstraint("language IN ('si', 'en', 'mixed')", name=op.f("ck_questions_language")),
        sa.CheckConstraint(
            "source <> 'past_paper' OR paper_id IS NOT NULL", name=op.f("ck_questions_paper_source")
        ),
        sa.CheckConstraint(
            "source IN ('past_paper', 'generated')", name=op.f("ck_questions_source")
        ),
        sa.CheckConstraint(
            "type IN ('mcq', 'structured', 'essay')", name=op.f("ck_questions_type")
        ),
        sa.CheckConstraint("marks > 0", name=op.f("ck_questions_marks")),
        sa.CheckConstraint("number > 0", name=op.f("ck_questions_number")),
        sa.ForeignKeyConstraint(
            ["paper_id"], ["papers.id"], name=op.f("fk_questions_paper_id_papers")
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"], ["subjects.id"], name=op.f("fk_questions_subject_id_subjects")
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_questions_topic_id_topics"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_questions")),
        sa.UniqueConstraint("paper_id", "number", "part", name=op.f("uq_questions_paper_id")),
    )
    op.create_index(
        "ix_questions_subject_topic", "questions", ["subject_id", "topic_id"], unique=False
    )
    op.create_table(
        "attempts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("earned_marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("possible_marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "earned_marks BETWEEN 0 AND possible_marks", name=op.f("ck_attempts_earned_marks")
        ),
        sa.CheckConstraint("possible_marks > 0", name=op.f("ck_attempts_possible_marks")),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_attempts_session_id_exam_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attempts")),
        sa.UniqueConstraint("session_id", name=op.f("uq_attempts_session_id")),
    )
    op.create_table(
        "mcq_options",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("label", sa.String(length=12), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint("position > 0", name=op.f("ck_mcq_options_position")),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name=op.f("fk_mcq_options_question_id_questions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mcq_options")),
        sa.UniqueConstraint("question_id", "id", name="uq_mcq_options_question_id"),
        sa.UniqueConstraint("question_id", "label", name="uq_mcq_options_question_label"),
        sa.UniqueConstraint("question_id", "position", name="uq_mcq_options_question_position"),
    )
    op.create_index(
        "uq_mcq_options_correct",
        "mcq_options",
        ["question_id"],
        unique=True,
        postgresql_where=sa.text("is_correct"),
    )
    op.create_table(
        "rubric_points",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.CheckConstraint("marks > 0", name=op.f("ck_rubric_points_marks")),
        sa.CheckConstraint("position > 0", name=op.f("ck_rubric_points_position")),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name=op.f("fk_rubric_points_question_id_questions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rubric_points")),
        sa.UniqueConstraint("question_id", "position", name=op.f("uq_rubric_points_question_id")),
    )
    op.create_table(
        "session_answers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("selected_option_id", sa.Integer(), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("question_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("question_deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("flagged", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("time_spent", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("position > 0", name=op.f("ck_session_answers_position")),
        sa.CheckConstraint(
            "question_deadline_at IS NULL OR "
            "(question_started_at IS NOT NULL AND question_deadline_at > question_started_at)",
            name=op.f("ck_session_answers_question_deadline"),
        ),
        sa.CheckConstraint("time_spent >= 0", name=op.f("ck_session_answers_time_spent")),
        sa.ForeignKeyConstraint(
            ["question_id", "selected_option_id"],
            ["mcq_options.question_id", "mcq_options.id"],
            name="fk_session_answers_selected_option",
        ),
        sa.ForeignKeyConstraint(
            ["question_id"], ["questions.id"], name=op.f("fk_session_answers_question_id_questions")
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["exam_sessions.id"],
            name=op.f("fk_session_answers_session_id_exam_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_answers")),
        sa.UniqueConstraint("session_id", "position", name="uq_session_answers_session_position"),
        sa.UniqueConstraint(
            "session_id", "question_id", name="uq_session_answers_session_question"
        ),
    )
    op.create_table(
        "grades",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("session_answer_id", sa.Integer(), nullable=False),
        sa.Column("awarded_marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column("possible_marks", sa.Numeric(precision=7, scale=2), nullable=False),
        sa.Column(
            "feedback", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "graded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "awarded_marks BETWEEN 0 AND possible_marks", name=op.f("ck_grades_awarded_marks")
        ),
        sa.CheckConstraint("possible_marks > 0", name=op.f("ck_grades_possible_marks")),
        sa.ForeignKeyConstraint(
            ["attempt_id"],
            ["attempts.id"],
            name=op.f("fk_grades_attempt_id_attempts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_answer_id"],
            ["session_answers.id"],
            name=op.f("fk_grades_session_answer_id_session_answers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_grades")),
        sa.UniqueConstraint("attempt_id", "session_answer_id", name=op.f("uq_grades_attempt_id")),
    )


def downgrade() -> None:
    op.drop_table("grades")
    op.drop_table("session_answers")
    op.drop_table("rubric_points")
    op.drop_table("mcq_options")
    op.drop_table("attempts")
    op.drop_table("questions")
    op.drop_table("exam_sessions")
    op.drop_table("textbook_chunks")
    op.drop_table("papers")
    op.drop_table("topics")
    op.drop_table("llm_usage")
    op.drop_table("documents")
    op.drop_table("users")
    op.drop_table("subjects")
