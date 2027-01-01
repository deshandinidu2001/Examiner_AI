"""Track subscription periods and successful grading usage."""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade() -> None:
    op.create_table(
        "student_subscriptions",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("paid_through", sa.DateTime(timezone=True)),
        sa.Column("cancel_at_end", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "grading_credits",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("operation", sa.String(100), primary_key=True),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("charged_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("grading_credits")
    op.drop_table("student_subscriptions")
