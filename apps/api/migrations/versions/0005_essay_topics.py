"""Store topic classification confidence for questions."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("questions", sa.Column("topic_confidence", sa.Float(), nullable=True))
    op.create_check_constraint(
        op.f("ck_questions_topic_confidence"), "questions", "topic_confidence BETWEEN 0 AND 1"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_questions_topic_confidence"), "questions", type_="check")
    op.drop_column("questions", "topic_confidence")
