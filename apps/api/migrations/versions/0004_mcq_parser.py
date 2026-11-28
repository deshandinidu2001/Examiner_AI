"""Track parsed MCQ provenance, coverage, and review status."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("papers", sa.Column("parse_status", sa.String(7)))
    op.add_column("papers", sa.Column("expected_question_count", sa.Integer()))
    op.create_check_constraint(
        op.f("ck_papers_parse_status"), "papers", "parse_status IN ('ready', 'partial')"
    )
    op.create_check_constraint(
        op.f("ck_papers_expected_question_count"), "papers", "expected_question_count > 0"
    )
    op.add_column("questions", sa.Column("raw_text", sa.Text()))
    op.add_column("questions", sa.Column("parse_confidence", sa.Float()))
    op.add_column("questions", sa.Column("source_pdf_page", sa.Integer()))
    op.create_check_constraint(
        op.f("ck_questions_parse_confidence"), "questions", "parse_confidence BETWEEN 0 AND 1"
    )
    op.create_check_constraint(
        op.f("ck_questions_source_pdf_page"), "questions", "source_pdf_page > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_questions_source_pdf_page"), "questions", type_="check")
    op.drop_constraint(op.f("ck_questions_parse_confidence"), "questions", type_="check")
    op.drop_column("questions", "source_pdf_page")
    op.drop_column("questions", "parse_confidence")
    op.drop_column("questions", "raw_text")
    op.drop_constraint(op.f("ck_papers_expected_question_count"), "papers", type_="check")
    op.drop_constraint(op.f("ck_papers_parse_status"), "papers", type_="check")
    op.drop_column("papers", "expected_question_count")
    op.drop_column("papers", "parse_status")
