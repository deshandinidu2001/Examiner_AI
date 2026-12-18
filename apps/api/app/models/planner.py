from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StudyPlan(Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        CheckConstraint("daily_minutes BETWEEN 10 AND 720", name="daily_minutes"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    exam_date: Mapped[date]
    subject_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    daily_minutes: Mapped[int] = mapped_column(SmallInteger)
    timezone: Mapped[str] = mapped_column(String(80))


class StudyTask(Base):
    __tablename__ = "study_tasks"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("study_plans.user_id", ondelete="CASCADE"), primary_key=True
    )
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))
    title: Mapped[str] = mapped_column(Text)
    href: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(30))
    minutes: Mapped[int] = mapped_column(SmallInteger)
    scheduled_for: Mapped[date | None]
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RevisionItem(Base):
    __tablename__ = "revision_items"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("study_plans.user_id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), primary_key=True)
    last_attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id"))
    lesson_id: Mapped[int | None] = mapped_column(ForeignKey("lessons.id"))
    due_on: Mapped[date]
    streak: Mapped[int] = mapped_column(SmallInteger)
