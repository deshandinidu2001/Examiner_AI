"""Store Part II independently of partially transcribed question rows."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("exam_sessions", sa.Column("booklet", JSONB()))
    op.add_column("exam_sessions", sa.Column("script", JSONB()))
    op.drop_constraint("possible_marks", "attempts", type_="check")
    op.create_check_constraint("possible_marks", "attempts", "possible_marks >= 0")


def downgrade() -> None:
    # Refuse a destructive downgrade while submissions still use the new format.
    op.execute("DO $$ BEGIN IF EXISTS (SELECT FROM exam_sessions WHERE booklet IS NOT NULL) "
               "THEN RAISE EXCEPTION 'Archive booklet sessions first'; END IF; END $$")
    op.drop_constraint("possible_marks", "attempts", type_="check")
    op.create_check_constraint("possible_marks", "attempts", "possible_marks > 0")
    op.drop_column("exam_sessions", "script")
    op.drop_column("exam_sessions", "booklet")
