"""Support marking schemes that accept several printed options."""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("uq_mcq_options_correct", table_name="mcq_options")


def downgrade() -> None:
    op.create_index(
        "uq_mcq_options_correct", "mcq_options", ["question_id"], unique=True,
        postgresql_where="is_correct",
    )
