"""undone approvals, approved statements, customer ageing, zakat and doubtful debts, order of the dashboard"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

PARTNERS = "'customer_balances', 'supplier_balances'"
KINDS = f"'trial_balance', 'chart_of_accounts', {PARTNERS}"
STATUSES = "'uploaded', 'draft', 'submitted', 'posted', 'superseded', 'cancelled'"


def allow(table: str, column: str, values: str) -> None:
    name = op.f(f"ck_{table}_{column}")
    op.drop_constraint(name, table)
    op.create_check_constraint(name, table, f"{column} IN ({values})")


def freeze_rows(statuses: str) -> None:
    op.execute(f"""
        CREATE OR REPLACE FUNCTION protect_import_row() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE batch_status text;
        BEGIN
            SELECT status INTO batch_status FROM import_batches WHERE id = OLD.batch_id;
            IF batch_status IN ({statuses}) THEN
                RAISE EXCEPTION 'import rows are frozen';
            END IF;
            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            IF NEW.raw IS DISTINCT FROM OLD.raw OR NEW.row_no <> OLD.row_no OR NEW.batch_id <> OLD.batch_id THEN
                RAISE EXCEPTION 'source cells are immutable';
            END IF;
            RETURN NEW;
        END $$;
    """)


def upgrade() -> None:
    allow("import_batches", "status", f"{STATUSES}, 'undone'")
    allow("import_batches", "kind", f"{KINDS}, 'customer_ageing'")
    allow("partner_balances", "kind", f"{PARTNERS}, 'customer_ageing'")
    freeze_rows("'posted', 'superseded', 'cancelled', 'undone'")
    op.add_column("partner_balances", sa.Column("bands", postgresql.JSONB(), nullable=True))
    op.add_column("partner_balance_lines", sa.Column("amounts", postgresql.ARRAY(sa.Numeric(20, 4)), nullable=True))

    op.create_table(
        "statement_approvals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("starts", sa.Date(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("compare", sa.String(20), nullable=False),
        sa.Column("report", postgresql.JSONB(), nullable=False),
        sa.Column("file_ar", sa.LargeBinary(), nullable=False),
        sa.Column("file_en", sa.LargeBinary(), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("cancelled_by", sa.UUID(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("compare IN ('year_end', 'last_year')", name=op.f("ck_statement_approvals_compare")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_statement_approvals_company_id")),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name=op.f("fk_statement_approvals_approved_by")),
        sa.ForeignKeyConstraint(["cancelled_by"], ["users.id"], name=op.f("fk_statement_approvals_cancelled_by")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_statement_approvals")),
    )
    op.create_index(
        "uq_one_active_approval", "statement_approvals", ["company_id", "starts", "as_of"], unique=True,
        postgresql_where=sa.text("cancelled_at IS NULL"),
    )  # fmt: skip
    op.execute("""
        CREATE FUNCTION protect_approval() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'approved statements are kept';
            END IF;
            IF OLD.cancelled_at IS NOT NULL
               OR (OLD.id, OLD.company_id, OLD.starts, OLD.as_of, OLD.compare, OLD.report, OLD.file_ar, OLD.file_en, OLD.sources, OLD.approved_by, OLD.approved_at)
               IS DISTINCT FROM
                  (NEW.id, NEW.company_id, NEW.starts, NEW.as_of, NEW.compare, NEW.report, NEW.file_ar, NEW.file_en, NEW.sources, NEW.approved_by, NEW.approved_at)
            THEN
                RAISE EXCEPTION 'approved statements are fixed';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER statement_approvals_protected BEFORE UPDATE OR DELETE ON statement_approvals
        FOR EACH ROW EXECUTE FUNCTION protect_approval();
    """)

    op.create_table(
        "calculations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("inputs", postgresql.JSONB(), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("kind IN ('zakat', 'doubtful_debts')", name=op.f("ck_calculations_kind")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_calculations_company_id")),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name=op.f("fk_calculations_updated_by")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calculations")),
        sa.UniqueConstraint("company_id", "kind", "as_of", name=op.f("uq_calculations_company_id")),
    )
    op.create_table(
        "dashboard_layouts",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("company_id", sa.UUID(), nullable=False),
        sa.Column("cards", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_dashboard_layouts_user_id")),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], name=op.f("fk_dashboard_layouts_company_id")),
        sa.PrimaryKeyConstraint("user_id", "company_id", name=op.f("pk_dashboard_layouts")),
    )


def downgrade() -> None:
    op.drop_table("dashboard_layouts")
    op.drop_table("calculations")
    op.drop_table("statement_approvals")
    op.execute("DROP FUNCTION protect_approval()")
    op.drop_column("partner_balance_lines", "amounts")
    op.drop_column("partner_balances", "bands")
    freeze_rows("'posted', 'superseded', 'cancelled'")
    # Fails, and changes nothing, while the books hold an undone approval or an ageing
    allow("partner_balances", "kind", PARTNERS)
    allow("import_batches", "kind", KINDS)
    allow("import_batches", "status", STATUSES)
