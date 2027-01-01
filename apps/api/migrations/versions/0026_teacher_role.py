"""Allow dedicated teacher accounts in the existing account store."""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_users_role"), "users", type_="check")
    op.create_check_constraint("role", "users", "role IN ('student', 'teacher', 'admin')")
    op.add_column("refresh_tokens", sa.Column("portal", sa.String(7), nullable=False,
                                             server_default="student"))
    op.create_check_constraint(
        "portal", "refresh_tokens", "portal IN ('student', 'teacher', 'admin')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM refresh_tokens WHERE portal <> 'student'")
    op.drop_constraint(op.f("ck_refresh_tokens_portal"), "refresh_tokens", type_="check")
    op.drop_column("refresh_tokens", "portal")
    op.execute("UPDATE users SET role = 'student' WHERE role = 'teacher'")
    op.drop_constraint(op.f("ck_users_role"), "users", type_="check")
    op.create_check_constraint("role", "users", "role IN ('student', 'admin')")
