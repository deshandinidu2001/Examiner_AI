from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StudentSubscription(Base):
    __tablename__ = "student_subscriptions"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    paid_through: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_end: Mapped[bool] = mapped_column(server_default=false())


class GradingCredit(Base):
    __tablename__ = "grading_credits"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    operation: Mapped[str] = mapped_column(String(100), primary_key=True)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    charged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
