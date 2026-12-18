"""Persist personal bookmarks for reviewed lesson notes."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "saved_lesson_notes",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("variant", sa.String(8), primary_key=True),
        sa.CheckConstraint("variant IN ('short', 'medium', 'detailed')", name="variant"),
    )


def downgrade() -> None:
    op.drop_table("saved_lesson_notes")
