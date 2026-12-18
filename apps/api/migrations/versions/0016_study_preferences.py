"""Persist study dates and availability by student."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "study_plans",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("exam_date", sa.Date(), nullable=False),
        sa.Column("subject_ids", ARRAY(sa.Integer()), nullable=False),
        sa.Column("weekdays", ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column("daily_minutes", sa.SmallInteger(), nullable=False),
        sa.Column("timezone", sa.String(80), nullable=False),
        sa.CheckConstraint("daily_minutes BETWEEN 10 AND 720", name="daily_minutes"),
    )


def downgrade() -> None:
    op.drop_table("study_plans")
