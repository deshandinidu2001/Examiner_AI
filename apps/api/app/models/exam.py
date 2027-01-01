from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("preferred_language IN ('si', 'en')", name="preferred_language"),
        CheckConstraint("role IN ('student', 'teacher', 'admin')", name="role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    password_hash: Mapped[str] = mapped_column(Text)
    preferred_language: Mapped[str] = mapped_column(String(2), server_default="en")
    role: Mapped[str] = mapped_column(String(7), server_default="student")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    Index("uq_users_email_lower", func.lower(email), unique=True)


class ExamSession(Base):
    __tablename__ = "exam_sessions"
    __table_args__ = (
        CheckConstraint(
            "(timer_mode = 'total_only' AND per_question_seconds IS NULL AND on_expiry IS NULL)"
            " OR (timer_mode = 'per_question' AND per_question_seconds IS NOT NULL"
            " AND per_question_seconds > 0 AND on_expiry IS NOT NULL)",
            name="timer_configuration",
        ),
        CheckConstraint("on_expiry IN ('lock_and_advance', 'warn_only')", name="on_expiry"),
        CheckConstraint("deadline_at > started_at", name="deadline"),
        CheckConstraint("status IN ('active', 'submitted', 'expired')", name="status"),
        CheckConstraint("mode IN ('mcq', 'essay', 'full')", name="mode"),
        CheckConstraint("current_position > 0", name="current_position"),
        Index("ix_exam_sessions_status_deadline", "status", "deadline_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("papers.id"))
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    activity: Mapped[str | None] = mapped_column(String(12))
    timer_mode: Mapped[str] = mapped_column(String(12), server_default="total_only")
    per_question_seconds: Mapped[int | None]
    on_expiry: Mapped[str | None] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(9), server_default="active")
    mode: Mapped[str] = mapped_column(String(5), server_default="mcq")
    current_position: Mapped[int] = mapped_column(server_default="1")
    active_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    booklet: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    script: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), deferred=True)


class SessionAnswer(Base):
    __tablename__ = "session_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "question_id", name="uq_session_answers_session_question"),
        UniqueConstraint("session_id", "position", name="uq_session_answers_session_position"),
        ForeignKeyConstraint(
            ["question_id", "selected_option_id"],
            ["mcq_options.question_id", "mcq_options.id"],
            name="fk_session_answers_selected_option",
        ),
        CheckConstraint("position > 0", name="position"),
        CheckConstraint("time_spent >= 0", name="time_spent"),
        CheckConstraint(
            "question_deadline_at IS NULL OR "
            "(question_started_at IS NOT NULL AND question_deadline_at > question_started_at)",
            name="question_deadline",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id", ondelete="CASCADE"))
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))
    position: Mapped[int]
    selected_option_id: Mapped[int | None]
    answer_text: Mapped[str | None] = mapped_column(Text)
    question_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    question_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    flagged: Mapped[bool] = mapped_column(Boolean, server_default=false())
    time_spent: Mapped[int] = mapped_column(server_default="0")


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (
        CheckConstraint("possible_marks >= 0", name="possible_marks"),
        CheckConstraint("earned_marks BETWEEN 0 AND possible_marks", name="earned_marks"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), unique=True
    )
    earned_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    possible_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Grade(Base):
    __tablename__ = "grades"
    __table_args__ = (
        UniqueConstraint("attempt_id", "session_answer_id"),
        CheckConstraint("possible_marks > 0", name="possible_marks"),
        CheckConstraint("awarded_marks BETWEEN 0 AND possible_marks", name="awarded_marks"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"))
    session_answer_id: Mapped[int] = mapped_column(
        ForeignKey("session_answers.id", ondelete="CASCADE")
    )
    awarded_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    possible_marks: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    feedback: Mapped[dict[str, object] | None] = mapped_column(JSONB(none_as_null=True))
    graded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MarkRecovery(Base):
    __tablename__ = "mark_recoveries"

    grade_id: Mapped[int] = mapped_column(
        ForeignKey("grades.id", ondelete="CASCADE"), primary_key=True
    )
    answer: Mapped[str] = mapped_column(Text)
    feedback: Mapped[dict] = mapped_column(JSONB)


class BookletRecovery(Base):
    __tablename__ = "booklet_recoveries"

    session_id: Mapped[int] = mapped_column(
        ForeignKey("exam_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSONB)
