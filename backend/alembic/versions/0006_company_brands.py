"""logo and colours of a company"""

import sqlalchemy as sa

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_brands",
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("logo", sa.LargeBinary(), nullable=True),
        sa.Column("primary", sa.String(7), nullable=True),
        sa.Column("accent", sa.String(7), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_company_brands_company_id")),
        sa.PrimaryKeyConstraint("company_id", name=op.f("pk_company_brands")),
    )


def downgrade() -> None:
    op.drop_table("company_brands")
