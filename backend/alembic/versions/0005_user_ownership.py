"""Add per-user ownership to personal trading data.

Revision ID: 0005
Revises: 0004
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect, text

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return name in inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    # Auth tables were originally created by SQLite metadata.create_all. Create them
    # explicitly for clean PostgreSQL/Alembic installations as well.
    if not _has_table("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(64), nullable=False, unique=True),
            sa.Column("password_hash", sa.String(255), nullable=False),
            sa.Column("role", sa.String(16), nullable=False, server_default="admin"),
            sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
    if not _has_table("auth_sessions"):
        op.create_table(
            "auth_sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])

    bind = op.get_bind()
    user_ids = [row[0] for row in bind.execute(text("SELECT id FROM users ORDER BY id")).fetchall()]
    personal_tables = ("holdings", "watchlist", "paper_accounts", "alert_rules")
    if not user_ids:
        # seed_demo.py used to add these rows before any login existed. They belong to nobody and
        # can be recreated by running the script again, so they must not block the upgrade.
        bind.execute(text(
            "DELETE FROM watchlist WHERE note = 'demo' AND instrument_id IN "
            "(SELECT id FROM instruments WHERE symbol LIKE 'DEMO-%')"
        ))
    has_legacy_data = any(bind.execute(text(f"SELECT 1 FROM {table} LIMIT 1")).first() for table in personal_tables)
    if has_legacy_data and len(user_ids) != 1:
        raise RuntimeError(
            f"Cannot safely assign existing personal data: expected exactly one login, found {len(user_ids)}. "
            "Back up the database. With no login, create one with scripts/create_user.py and retry; "
            "with several, decide who owns the data before retrying migration 0005."
        )

    for table in personal_tables:
        op.add_column(table, sa.Column("user_id", sa.Integer(), nullable=True))
        if user_ids:
            bind.execute(text(f"UPDATE {table} SET user_id = :owner WHERE user_id IS NULL"),
                         {"owner": user_ids[0]})
        with op.batch_alter_table(table) as batch:
            batch.alter_column("user_id", existing_type=sa.Integer(), nullable=False)
            batch.create_foreign_key(
                f"fk_{table}_user_id_users", "users", ["user_id"], ["id"], ondelete="CASCADE"
            )
            batch.create_index(f"ix_{table}_user_id", ["user_id"], unique=False)

    with op.batch_alter_table("watchlist") as batch:
        batch.drop_constraint("uq_watchlist_instrument", type_="unique")
        batch.create_unique_constraint("uq_watchlist_user_instrument", ["user_id", "instrument_id"])


def downgrade() -> None:
    with op.batch_alter_table("watchlist") as batch:
        batch.drop_constraint("uq_watchlist_user_instrument", type_="unique")
        batch.create_unique_constraint("uq_watchlist_instrument", ["instrument_id"])
    for table in ("alert_rules", "paper_accounts", "holdings", "watchlist"):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_user_id")
            batch.drop_constraint(f"fk_{table}_user_id_users", type_="foreignkey")
            batch.drop_column("user_id")
    # Auth tables are retained on downgrade because they may predate this migration
    # in SQLite deployments and contain active user credentials/sessions.
