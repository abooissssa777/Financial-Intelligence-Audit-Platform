"""answers about cash and the parts of liabilities due within a year"""

import sqlalchemy as sa

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

OLD = "kind IN ('reclass', 'dividends', 'prior_year', 'capitalised')"
NEW = OLD[:-1] + ", 'asset_payables', 'asset_receivables', 'asset_financed', 'loans_received', 'lease_due', 'loans_due')"


def set_kinds(rule: str) -> None:
    op.drop_constraint(op.f("ck_statement_entries_kind"), "statement_entries")
    op.create_check_constraint(op.f("ck_statement_entries_kind"), "statement_entries", rule)


def upgrade() -> None:
    op.add_column("statement_entries", sa.Column("starts", sa.Date(), nullable=True))
    set_kinds(NEW)


def downgrade() -> None:
    op.execute(f"DELETE FROM statement_entries WHERE NOT ({OLD})")
    set_kinds(OLD)
    op.drop_column("statement_entries", "starts")
