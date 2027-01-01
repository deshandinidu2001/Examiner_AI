"""Create teacher-owned classes and student memberships."""

import sqlalchemy as sa
from alembic import op

revision = "0027"
down_revision = "0026"


def upgrade() -> None:
    op.create_table(
        "tuition_classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("teacher_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("subject_id", sa.Integer(), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("join_code", sa.String(12), unique=True),
    )
    op.create_table(
        "tuition_memberships",
        sa.Column("class_id", sa.Integer(),
                  sa.ForeignKey("tuition_classes.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("student_id", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
        sa.Column("left_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("tuition_memberships")
    op.drop_table("tuition_classes")
