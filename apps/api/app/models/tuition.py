from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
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
