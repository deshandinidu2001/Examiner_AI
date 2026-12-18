"""Allow reviewed lessons to be featured as free samples."""

import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("sample", sa.Boolean(), server_default=sa.false(),
                                      nullable=False))


def downgrade() -> None:
    op.drop_column("lessons", "sample")
