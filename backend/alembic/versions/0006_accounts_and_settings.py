"""Owner control of logins, and saved settings per user.

Revision ID: 0006
Revises: 0005
"""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("active", sa.Integer(), nullable=False, server_default="1"))
        batch.add_column(sa.Column("must_change_password", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    # SQLite development databases may already have it from create_all.
    if "user_settings" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "user_settings",
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("broker_number", sa.Integer(), nullable=True),
            sa.Column("notify_browser", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("notify_kinds", sa.JSON(), nullable=True),
            sa.Column("quiet_start", sa.Integer(), nullable=True),
            sa.Column("quiet_end", sa.Integer(), nullable=True),
            sa.Column("email", sa.String(254), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("user_settings")
    with op.batch_alter_table("users") as batch:
        for column in ("last_login_at", "must_change_password", "active"):
            batch.drop_column(column)
