"""Store the active question and mode for server-timed exams."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exam_sessions", sa.Column("mode", sa.String(5), nullable=False, server_default="mcq")
    )
    op.add_column(
        "exam_sessions",
        sa.Column("current_position", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("exam_sessions", sa.Column("active_since", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        op.f("ck_exam_sessions_mode"), "exam_sessions", "mode IN ('mcq', 'essay', 'full')"
    )
    op.create_check_constraint(
        op.f("ck_exam_sessions_current_position"), "exam_sessions", "current_position > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_exam_sessions_current_position"), "exam_sessions", type_="check")
    op.drop_constraint(op.f("ck_exam_sessions_mode"), "exam_sessions", type_="check")
    op.drop_column("exam_sessions", "active_since")
    op.drop_column("exam_sessions", "current_position")
    op.drop_column("exam_sessions", "mode")
