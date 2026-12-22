"""Store source-checked layouts for structured written papers."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0022"
down_revision = "0021"


def upgrade() -> None:
    op.add_column("papers", sa.Column("reviewed_booklet", JSONB, nullable=True))


def downgrade() -> None:
    op.drop_column("papers", "reviewed_booklet")
