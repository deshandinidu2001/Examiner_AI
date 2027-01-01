from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TuitionClass(Base):
    __tablename__ = "tuition_classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    join_code: Mapped[str | None] = mapped_column(String(12), unique=True)


class TuitionMembership(Base):
    __tablename__ = "tuition_memberships"

    class_id: Mapped[int] = mapped_column(
        ForeignKey("tuition_classes.id", ondelete="CASCADE"), primary_key=True,
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True,
    )
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ClassAssignment(Base):
    __tablename__ = "class_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("tuition_classes.id", ondelete="CASCADE"),
                                         index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"))
    title: Mapped[str] = mapped_column(String(120))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ClassAttempt(Base):
    __tablename__ = "class_attempts"

    assignment_id: Mapped[int] = mapped_column(
        ForeignKey("class_assignments.id", ondelete="CASCADE"), primary_key=True,
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    session_id: Mapped[int] = mapped_column(ForeignKey("exam_sessions.id", ondelete="CASCADE"),
                                           unique=True)


class ClassHomework(Base):
    __tablename__ = "class_homework"
    __table_args__ = (UniqueConstraint("assignment_id", "question_id", "position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(
        ForeignKey("class_assignments.id", ondelete="CASCADE"),
    )
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"))
    position: Mapped[int]
    focus: Mapped[str] = mapped_column(Text)
    instruction: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HomeworkAnswer(Base):
    __tablename__ = "homework_answers"

    homework_id: Mapped[int] = mapped_column(
        ForeignKey("class_homework.id", ondelete="CASCADE"), primary_key=True,
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    answer: Mapped[str] = mapped_column(Text)
