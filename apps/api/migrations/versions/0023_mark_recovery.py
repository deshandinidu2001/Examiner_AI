"""Keep a practice rewrite separate from the marked exam answer."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0022"


def upgrade() -> None:
    op.create_table(
        "mark_recoveries",
        sa.Column(
            "grade_id",
            sa.Integer(),
            sa.ForeignKey("grades.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("feedback", JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("mark_recoveries")
