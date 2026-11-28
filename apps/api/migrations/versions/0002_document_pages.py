"""Store independently resumable PDF pages."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_pages",
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("source_sha256", sa.String(64), nullable=False),
        sa.Column("extraction_profile", sa.String(120), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("method", sa.String(8), nullable=False),
        sa.Column("language", sa.String(5)),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("document_id", "page_number", name=op.f("pk_document_pages")),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_pages_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("page_number > 0", name=op.f("ck_document_pages_page_number")),
        sa.CheckConstraint("method IN ('embedded', 'ocr')", name=op.f("ck_document_pages_method")),
        sa.CheckConstraint(
            "language IN ('si', 'en', 'mixed')", name=op.f("ck_document_pages_language")
        ),
        sa.CheckConstraint(
            "quality_score BETWEEN 0 AND 1", name=op.f("ck_document_pages_quality_score")
        ),
    )


def downgrade() -> None:
    op.drop_table("document_pages")
