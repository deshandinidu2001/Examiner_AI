from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class OfflinePack(Base):
    __tablename__ = "offline_packs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    key: Mapped[dict] = mapped_column(JSONB)


class OfflineAttempt(Base):
    __tablename__ = "offline_attempts"
    __table_args__ = (UniqueConstraint("pack_id", "attempt_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pack_id: Mapped[UUID] = mapped_column(ForeignKey("offline_packs.id", ondelete="CASCADE"))
    attempt_id: Mapped[UUID] = mapped_column(Uuid)
    correct: Mapped[int]
    total: Mapped[int]
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
