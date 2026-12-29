"""transactions without cash, and finance costs owed"""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD = (
    "kind IN ('reclass', 'dividends', 'prior_year', 'capitalised', 'asset_payables', 'asset_receivables', 'asset_financed', "
    "'loans_received', 'lease_due', 'loans_due')"
)
NEW = OLD[:-1] + ", 'non_cash', 'interest_payables')"


def set_rules(kinds: str, lines: str) -> None:
    for name, rule in (("kind", kinds), ("lines", f"({lines}) = (from_line IS NOT NULL AND to_line IS NOT NULL)")):
        op.drop_constraint(op.f(f"ck_statement_entries_{name}"), "statement_entries")
        op.create_check_constraint(op.f(f"ck_statement_entries_{name}"), "statement_entries", rule)


def upgrade() -> None:
    set_rules(NEW, "kind IN ('reclass', 'non_cash')")


def downgrade() -> None:
    op.execute("DELETE FROM statement_entries WHERE kind IN ('non_cash', 'interest_payables')")
    set_rules(OLD, "kind = 'reclass'")
