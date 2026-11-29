from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TopicProfile(Base):
    __tablename__ = "topic_profiles"
    __table_args__ = (
        CheckConstraint("possible > 0 AND awarded BETWEEN 0 AND possible", name="marks"),
        CheckConstraint("observations > 0", name="observations"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[int] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True
    )
    awarded: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    possible: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    observations: Mapped[int]
