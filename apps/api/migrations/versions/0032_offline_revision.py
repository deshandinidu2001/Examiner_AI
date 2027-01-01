"""Store issued offline marking keys and deduplicated sync results."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0032"
down_revision = "0031"


def upgrade() -> None:
    op.create_table(
        "offline_packs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("lessons.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("key", JSONB(), nullable=False),
    )
    op.create_table(
        "offline_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pack_id", sa.Uuid(), sa.ForeignKey("offline_packs.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("correct", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("pack_id", "attempt_id"),
    )


def downgrade() -> None:
    op.drop_table("offline_attempts")
    op.drop_table("offline_packs")
