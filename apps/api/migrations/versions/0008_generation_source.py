"""Link a generated question and its model answer to a textbook chunk."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("model_answer", sa.Text()))
    op.add_column("questions", sa.Column("reference_chunk_id", sa.Integer()))
    op.create_foreign_key(
        op.f("fk_questions_reference_chunk_id_textbook_chunks"),
        "questions",
        "textbook_chunks",
        ["reference_chunk_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_questions_reference_chunk_id_textbook_chunks"),
        "questions",
        type_="foreignkey",
    )
    op.drop_column("questions", "reference_chunk_id")
    op.drop_column("questions", "model_answer")
