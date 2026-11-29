"""Store cumulative topic scores and include previously graded attempts."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "topic_profiles",
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "topic_id",
            sa.Integer(),
            sa.ForeignKey("topics.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("awarded", sa.Numeric(14, 2), nullable=False),
        sa.Column("possible", sa.Numeric(14, 2), nullable=False),
        sa.Column("observations", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "possible > 0 AND awarded BETWEEN 0 AND possible", name=op.f("ck_topic_profiles_marks")
        ),
        sa.CheckConstraint("observations > 0", name=op.f("ck_topic_profiles_observations")),
    )
    op.execute("""
        INSERT INTO topic_profiles (user_id, topic_id, awarded, possible, observations)
        SELECT e.user_id, q.topic_id, sum(g.awarded_marks), sum(g.possible_marks), count(*)
        FROM grades g
        JOIN attempts a ON a.id = g.attempt_id
        JOIN exam_sessions e ON e.id = a.session_id
        JOIN session_answers sa ON sa.id = g.session_answer_id
        JOIN questions q ON q.id = sa.question_id
        WHERE q.topic_id IS NOT NULL
        GROUP BY e.user_id, q.topic_id
    """)


def downgrade() -> None:
    op.drop_table("topic_profiles")
