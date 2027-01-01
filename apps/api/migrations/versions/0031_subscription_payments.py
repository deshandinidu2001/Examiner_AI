"""Record provider subscriptions, checkout orders and verified payment receipts."""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"


def upgrade() -> None:
    op.add_column("student_subscriptions", sa.Column("provider_id", sa.String(40)))
    op.create_unique_constraint(None, "student_subscriptions", ["provider_id"])
    op.create_table(
        "checkout_orders",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "subscription_receipts",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("order_id", sa.String(40),
                  sa.ForeignKey("checkout_orders.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("subscription_receipts")
    op.drop_table("checkout_orders")
    op.drop_constraint(op.f("uq_student_subscriptions_provider_id"), "student_subscriptions",
                       type_="unique")
    op.drop_column("student_subscriptions", "provider_id")
