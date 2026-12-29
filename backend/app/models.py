import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

MONEY = Numeric(20, 4)


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def one_of(column: str, values) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(str(v)) for v in values)})", name=column)


class Role(enum.StrEnum):
    accountant = "accountant"
    financial_manager = "financial_manager"
    internal_auditor = "internal_auditor"
    executive = "executive"


class AccountType(enum.StrEnum):
    asset = "asset"
    liability = "liability"
    equity = "equity"
    income = "income"
    expense = "expense"


class ImportKind(enum.StrEnum):
    trial_balance = "trial_balance"
    chart_of_accounts = "chart_of_accounts"
    customer_balances = "customer_balances"
    supplier_balances = "supplier_balances"
    customer_ageing = "customer_ageing"


# Lists of customers or suppliers with a balance each. The ageing also spreads each balance over the days it is overdue
PARTNER_KINDS = (ImportKind.customer_balances, ImportKind.supplier_balances, ImportKind.customer_ageing)


class BatchStatus(enum.StrEnum):
    uploaded = "uploaded"  # file stored, columns not mapped yet
    draft = "draft"  # mapped and validated, still editable
    submitted = "submitted"  # waiting for approval, frozen
    posted = "posted"
    superseded = "superseded"  # posted once, later replaced with authorization
    undone = "undone"  # posted once, then its approval was taken back; a new draft holds its rows
    cancelled = "cancelled"


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)  # stored lower-case
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(Text)
    recovery_hash: Mapped[str | None] = mapped_column(String(255))  # desktop only
    is_system_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = now()
    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[uuid.UUID] = pk()
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name_ar: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str] = mapped_column(String(200))
    base_currency: Mapped[str] = mapped_column(String(3), default="SAR")
    balance_tolerance: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0.01"))
    require_separate_approver: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = now()
    __table_args__ = (CheckConstraint("balance_tolerance >= 0 AND balance_tolerance <= 1", name="tolerance"),)


class CompanyBrand(Base):
    """The logo and colours of a company, for its reports and the program."""

    __tablename__ = "company_brands"
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)  # always PNG, made by brand.py
    primary: Mapped[str | None] = mapped_column(String(7))
    accent: Mapped[str | None] = mapped_column(String(7))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Membership(Base):
    __tablename__ = "memberships"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(30))
    user: Mapped[User] = relationship(back_populates="memberships")
    company: Mapped[Company] = relationship()
    __table_args__ = (one_of("role", Role),)


class FiscalYear(Base):
    __tablename__ = "fiscal_years"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    periods: Mapped[list["FiscalPeriod"]] = relationship(
        back_populates="fiscal_year", order_by="FiscalPeriod.number"
    )
    __table_args__ = (
        UniqueConstraint("company_id", "start_date"),
        CheckConstraint("end_date > start_date", name="dates"),
    )


class FiscalPeriod(Base):
    __tablename__ = "fiscal_periods"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    fiscal_year_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fiscal_years.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    fiscal_year: Mapped[FiscalYear] = relationship(back_populates="periods")
    # (company_id, id) is the target of composite keys that stop cross-company references.
    __table_args__ = (UniqueConstraint("company_id", "id"), UniqueConstraint("fiscal_year_id", "number"))


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    code: Mapped[str] = mapped_column(String(50))
    name_ar: Mapped[str | None] = mapped_column(String(300))
    name_en: Mapped[str | None] = mapped_column(String(300))
    # NULL means "not classified": it is never guessed, a user has to confirm it.
    type: Mapped[str | None] = mapped_column(String(20))
    # The part of the statement inside the type, such as current assets. NULL until known or confirmed.
    section: Mapped[str | None] = mapped_column(String(40))
    is_contra: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # reduces its section
    group_name: Mapped[str | None] = mapped_column(String(300))  # the source system's own group, as written there
    # The statement line a user confirmed for this account (engine/lines.py). NULL stops the statements.
    statement_line: Mapped[str | None] = mapped_column(String(40))
    parent_code: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source_batch_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("import_batches.id"))
    created_at: Mapped[datetime] = now()
    __table_args__ = (
        UniqueConstraint("company_id", "code"),
        UniqueConstraint("company_id", "id", name="uq_accounts_company_id_id"),
        one_of("type", AccountType),
        CheckConstraint("section IS NULL OR (type IS NOT NULL AND starts_with(section, type || '_'))", name="section"),
        CheckConstraint("name_ar IS NOT NULL OR name_en IS NOT NULL", name="has_name"),
    )


class ImportFile(Base):
    """The uploaded file, byte for byte. A database trigger forbids changing or deleting it."""

    __tablename__ = "import_files"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    size: Mapped[int] = mapped_column(Integer)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = now()


class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    file_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_files.id"))
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default=BatchStatus.uploaded)
    sheet: Mapped[str | None] = mapped_column(String(100))
    header_row: Mapped[int | None] = mapped_column(Integer)  # 1-based, as shown in Excel
    header_rows: Mapped[int] = mapped_column(Integer, default=1)
    mapping: Mapped[dict | None] = mapped_column(JSONB)  # field -> 0-based column
    period_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    movement_scope: Mapped[str | None] = mapped_column(String(10))
    create_missing_accounts: Mapped[bool] = mapped_column(Boolean, default=False)
    choices: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")  # classes the user confirmed
    summary: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = now()
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(Text)
    file: Mapped[ImportFile] = relationship()
    period: Mapped[FiscalPeriod | None] = relationship()
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "period_id"], ["fiscal_periods.company_id", "fiscal_periods.id"], name="fk_import_batches_period"),
        one_of("kind", ImportKind),
        one_of("status", BatchStatus),
        one_of("movement_scope", ["month", "ytd"]),
    )


class ImportRow(Base):
    """One source row. `raw` never changes; user corrections sit beside it in `corrections`."""

    __tablename__ = "import_rows"
    id: Mapped[uuid.UUID] = pk()
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id"))
    row_no: Mapped[int] = mapped_column(Integer)
    raw: Mapped[list] = mapped_column(JSONB)
    corrections: Mapped[dict] = mapped_column(JSONB, default=dict)
    excluded: Mapped[bool] = mapped_column(Boolean, default=False)
    exclusion_reason: Mapped[str | None] = mapped_column(Text)
    issues: Mapped[list] = mapped_column(JSONB, default=list)
    has_error: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("batch_id", "row_no"),)


class TrialBalance(Base):
    __tablename__ = "trial_balances"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id"), unique=True)
    movement_scope: Mapped[str] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    posted_at: Mapped[datetime] = now()
    period: Mapped[FiscalPeriod] = relationship()
    batch: Mapped[ImportBatch] = relationship()
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "period_id"], ["fiscal_periods.company_id", "fiscal_periods.id"], name="fk_trial_balances_period"),
        UniqueConstraint("company_id", "id"),
        Index("uq_one_active_tb", "company_id", "period_id", unique=True, postgresql_where=text("is_active")),
    )


class TrialBalanceLine(Base):
    """Posted figures. A database trigger forbids changing or deleting them."""

    __tablename__ = "trial_balance_lines"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    trial_balance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    source_row_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_rows.id"))
    source_name: Mapped[str | None] = mapped_column(String(300))
    # NULL means the source had no such column, which is different from zero.
    opening_debit: Mapped[Decimal | None] = mapped_column(MONEY)
    opening_credit: Mapped[Decimal | None] = mapped_column(MONEY)
    movement_debit: Mapped[Decimal | None] = mapped_column(MONEY)
    movement_credit: Mapped[Decimal | None] = mapped_column(MONEY)
    closing_debit: Mapped[Decimal] = mapped_column(MONEY)
    closing_credit: Mapped[Decimal] = mapped_column(MONEY)
    closing_derived: Mapped[bool] = mapped_column(Boolean, default=False)
    account: Mapped[Account] = relationship(overlaps="trial_balance")
    __table_args__ = (
        ForeignKeyConstraint(
            ["company_id", "trial_balance_id"],
            ["trial_balances.company_id", "trial_balances.id"],
            name="fk_tb_lines_trial_balance",
        ),
        ForeignKeyConstraint(
            ["company_id", "account_id"], ["accounts.company_id", "accounts.id"], name="fk_tb_lines_account"
        ),
        UniqueConstraint("trial_balance_id", "account_id"),
    )


class PartnerBalance(Base):
    """Closing balances of all customers, or of all suppliers, at the end of a period."""

    __tablename__ = "partner_balances"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    batch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_batches.id"), unique=True)
    kind: Mapped[str] = mapped_column(String(30))
    # Ageing only, in the order of the file: [{"label": "1-30", "first": 1, "last": 30}], days overdue, None when open
    bands: Mapped[list | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    posted_at: Mapped[datetime] = now()
    period: Mapped[FiscalPeriod] = relationship()
    batch: Mapped[ImportBatch] = relationship()
    __table_args__ = (
        ForeignKeyConstraint(["company_id", "period_id"], ["fiscal_periods.company_id", "fiscal_periods.id"], name="fk_partner_balances_period"),
        UniqueConstraint("company_id", "id"),
        one_of("kind", PARTNER_KINDS),
        Index("uq_one_active_partner_balance", "company_id", "period_id", "kind", unique=True, postgresql_where=text("is_active")),
    )


class PartnerBalanceLine(Base):
    """Posted figures. A database trigger forbids changing or deleting them."""

    __tablename__ = "partner_balance_lines"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    partner_balance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    source_row_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("import_rows.id"))
    name: Mapped[str] = mapped_column(String(300))
    balance: Mapped[Decimal] = mapped_column(MONEY)  # debit-positive
    amounts: Mapped[list[Decimal] | None] = mapped_column(ARRAY(MONEY))  # ageing only: one for each band
    __table_args__ = (
        ForeignKeyConstraint(
            ["company_id", "partner_balance_id"], ["partner_balances.company_id", "partner_balances.id"],
            name="fk_partner_lines_balance",
        ),
    )  # fmt: skip


class PartnerPlacement(Base):
    """Where a user chose to show one partner's balance when it is on the opposite side."""

    __tablename__ = "partner_placements"
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(30), primary_key=True)
    name: Mapped[str] = mapped_column(String(300), primary_key=True)
    line: Mapped[str] = mapped_column(String(40))
    __table_args__ = (one_of("kind", (ImportKind.customer_balances, ImportKind.supplier_balances)),)


# What the statements ask because balances cannot say it (engine/statements.py). The amount may be zero: "none"
ANSWER_KINDS = ("asset_payables", "asset_receivables", "asset_financed", "loans_received", "lease_due", "loans_due", "interest_payables")


class StatementEntry(Base):
    """A documented decision about presentation. It never changes a posted balance, and is cancelled, not deleted."""

    __tablename__ = "statement_entries"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    starts: Mapped[date | None] = mapped_column(Date)  # an amount of a period, from here to as_of
    as_of: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(MONEY)
    from_line: Mapped[str | None] = mapped_column(String(40))
    to_line: Mapped[str | None] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = now()
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        one_of("kind", ("reclass", "dividends", "prior_year", "capitalised", "non_cash", *ANSWER_KINDS)),
        CheckConstraint("(kind IN ('reclass', 'non_cash')) = (from_line IS NOT NULL AND to_line IS NOT NULL)", name="lines"),
    )


class StatementApproval(Base):
    """Approved statements exactly as they stood. A database trigger forbids changing the figures or deleting them."""

    __tablename__ = "statement_approvals"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    starts: Mapped[date] = mapped_column(Date)
    as_of: Mapped[date] = mapped_column(Date)
    compare: Mapped[str] = mapped_column(String(20))
    report: Mapped[dict] = mapped_column(JSONB)
    file_ar: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    file_en: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sources: Mapped[list] = mapped_column(JSONB)  # the imports the figures rest on
    note: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime] = now()
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (
        one_of("compare", ("year_end", "last_year")),
        Index("uq_one_active_approval", "company_id", "starts", "as_of", unique=True, postgresql_where=text("cancelled_at IS NULL")),
    )


CALCULATIONS = ("zakat", "doubtful_debts")


class Calculation(Base):
    """What a user decided for a calculation at one date. The figures themselves are worked out from the books each time."""

    __tablename__ = "calculations"
    id: Mapped[uuid.UUID] = pk()
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"))
    kind: Mapped[str] = mapped_column(String(20))
    as_of: Mapped[date] = mapped_column(Date)
    inputs: Mapped[dict] = mapped_column(JSONB)
    updated_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    __table_args__ = (one_of("kind", CALCULATIONS), UniqueConstraint("company_id", "kind", "as_of"))


class DashboardLayout(Base):
    """The order one user gave the dashboard's cards."""

    __tablename__ = "dashboard_layouts"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), primary_key=True)
    cards: Mapped[list] = mapped_column(JSONB)


class AuditLog(Base):
    """Append-only: a database trigger forbids UPDATE and DELETE."""

    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"), index=True)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(45))
