"""recovery code for installations where nobody else can reset a password"""

import sqlalchemy as sa

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("recovery_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "recovery_hash")
