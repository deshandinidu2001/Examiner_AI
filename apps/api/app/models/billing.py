from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StudentSubscription(Base):
    __tablename__ = "student_subscriptions"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    paid_through: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_end: Mapped[bool] = mapped_column(server_default=false())
    provider_id: Mapped[str | None] = mapped_column(String(40), unique=True)


class GradingCredit(Base):
    __tablename__ = "grading_credits"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    operation: Mapped[str] = mapped_column(String(100), primary_key=True)
    reserved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    charged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CheckoutOrder(Base):
    __tablename__ = "checkout_orders"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SubscriptionReceipt(Base):
    __tablename__ = "subscription_receipts"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("checkout_orders.id", ondelete="CASCADE"),
                                         index=True)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
