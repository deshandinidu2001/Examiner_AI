"""Track textbook chunk token counts and embedding provenance."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("textbook_chunks", sa.Column("token_count", sa.Integer()))
    op.add_column("textbook_chunks", sa.Column("source_sha256", sa.String(64)))
    op.add_column("textbook_chunks", sa.Column("extraction_profile", sa.String(120)))
    op.add_column("textbook_chunks", sa.Column("embedding_profile", sa.String(120)))
    op.create_check_constraint(
        op.f("ck_textbook_chunks_token_count"), "textbook_chunks", "token_count > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_textbook_chunks_token_count"), "textbook_chunks", type_="check")
    op.drop_column("textbook_chunks", "embedding_profile")
    op.drop_column("textbook_chunks", "extraction_profile")
    op.drop_column("textbook_chunks", "source_sha256")
    op.drop_column("textbook_chunks", "token_count")
