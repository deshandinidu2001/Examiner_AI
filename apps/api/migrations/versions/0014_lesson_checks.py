"""Link reviewed questions to lessons and distinguish learning attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lesson_questions",
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.add_column(
        "exam_sessions", sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id"))
    )
    op.add_column("exam_sessions", sa.Column("activity", sa.String(12)))


def downgrade() -> None:
    op.drop_column("exam_sessions", "activity")
    op.drop_column("exam_sessions", "lesson_id")
    op.drop_table("lesson_questions")
