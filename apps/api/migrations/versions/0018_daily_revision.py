"""Keep one spaced revision record for each student and assessed question."""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "revision_items",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("study_plans.user_id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), primary_key=True),
        sa.Column("last_attempt_id", sa.Integer(), sa.ForeignKey("attempts.id"), nullable=False),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id")),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("streak", sa.SmallInteger(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("revision_items")
