"""Link class assignments to student-owned timed exams."""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"


def upgrade() -> None:
    op.create_table(
        "class_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("tuition_classes.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("paper_id", sa.Integer(), sa.ForeignKey("papers.id"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "class_attempts",
        sa.Column("assignment_id", sa.Integer(),
                  sa.ForeignKey("class_assignments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("session_id", sa.Integer(), sa.ForeignKey("exam_sessions.id", ondelete="CASCADE"),
                  nullable=False, unique=True),
    )


def downgrade() -> None:
    op.drop_table("class_attempts")
    op.drop_table("class_assignments")
