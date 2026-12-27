"""statement section and offsetting flag on accounts, confirmed classes on imports"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("section", sa.String(length=40), nullable=True))
    op.add_column("accounts", sa.Column("is_contra", sa.Boolean(), server_default="false", nullable=False))
    op.add_column("accounts", sa.Column("group_name", sa.String(length=300), nullable=True))
    op.create_check_constraint(
        op.f("ck_accounts_section"),
        "accounts",
        "section IS NULL OR (type IS NOT NULL AND starts_with(section, type || '_'))",
    )
    op.add_column("import_batches", sa.Column("choices", postgresql.JSONB(), server_default="{}", nullable=False))


def downgrade() -> None:
    op.drop_column("import_batches", "choices")
    op.drop_constraint(op.f("ck_accounts_section"), "accounts")
    op.drop_column("accounts", "group_name")
    op.drop_column("accounts", "is_contra")
    op.drop_column("accounts", "section")
