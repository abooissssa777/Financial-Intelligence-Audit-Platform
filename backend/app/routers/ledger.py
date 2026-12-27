"""Fiscal periods, chart of accounts, posted trial balances and the audit log of one company."""

import calendar
import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import audit
from ..db import get_db
from ..engine.chart import in_cycle
from ..engine.classes import Class, parse
from ..engine.numbers import money
from ..errors import fail
from ..models import (
    Account,
    AuditLog,
    BatchStatus,
    FiscalPeriod,
    FiscalYear,
    ImportBatch,
    TrialBalance,
    TrialBalanceLine,
    User,
)
from ..reporting import used_accounts
from ..security import Scope, in_company

router = APIRouter(prefix="/api/companies/{company_id}", tags=["ledger"])


class FiscalYearIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    start_date: date


class PeriodPatch(BaseModel):
    is_closed: bool
    reason: str = Field(min_length=3, max_length=500)


class AccountIn(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    name_ar: str | None = Field(None, max_length=300)
    name_en: str | None = Field(None, max_length=300)
    class_: str | None = Field(None, alias="class")
    parent_code: str | None = Field(None, max_length=50)


class AccountPatch(BaseModel):
    name_ar: str | None = Field(None, max_length=300)
    name_en: str | None = Field(None, max_length=300)
    parent_code: str | None = Field(None, max_length=50)
    is_active: bool | None = None


class ClassifyIn(BaseModel):
    account_ids: list[uuid.UUID] = Field(min_length=1, max_length=5000)
    class_: str = Field(alias="class")


def period_out(p: FiscalPeriod) -> dict:
    return {"id": p.id, "number": p.number, "start_date": p.start_date, "end_date": p.end_date, "is_closed": p.is_closed}


def _class(key: str) -> Class:
    if not (c := parse(key)):
        raise fail(422, "class_invalid")
    return c


def account_out(a: Account) -> dict:
    return {
        "id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "type": a.type, "section": a.section,
        "is_contra": a.is_contra, "group_name": a.group_name, "parent_code": a.parent_code, "is_active": a.is_active,
    }  # fmt: skip


@router.get("/fiscal-years")
def fiscal_years(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    years = db.scalars(
        select(FiscalYear).options(selectinload(FiscalYear.periods)).where(FiscalYear.company_id == s.company.id)
        .order_by(FiscalYear.start_date.desc())
    )  # fmt: skip
    return [
        {"id": y.id, "name": y.name, "start_date": y.start_date, "end_date": y.end_date, "periods": [period_out(p) for p in y.periods]}
        for y in years
    ]  # fmt: skip


@router.post("/fiscal-years", status_code=201)
def add_fiscal_year(
    body: FiscalYearIn, request: Request, s: Scope = Depends(in_company("manage_periods")), db: Session = Depends(get_db)
):
    if body.start_date.day != 1:
        raise fail(422, "year_start_first_of_month")
    starts = []
    y, m = body.start_date.year, body.start_date.month
    for _ in range(12):
        starts.append(date(y, m, 1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    ends = [d.replace(day=calendar.monthrange(d.year, d.month)[1]) for d in starts]
    if db.scalar(
        select(FiscalYear.id).where(
            FiscalYear.company_id == s.company.id, FiscalYear.start_date <= ends[-1], FiscalYear.end_date >= starts[0]
        )
    ):
        raise fail(409, "year_overlaps")
    year = FiscalYear(
        id=uuid.uuid4(), company_id=s.company.id, name=body.name, start_date=starts[0], end_date=ends[-1]
    )
    db.add(year)
    db.flush()
    for n, (a, b) in enumerate(zip(starts, ends, strict=True), 1):
        db.add(FiscalPeriod(company_id=s.company.id, fiscal_year_id=year.id, number=n, start_date=a, end_date=b))
    audit.record(
        db, request, "fiscal_year.create", "fiscal_year", year.id, user_id=s.user.id, company_id=s.company.id,
        after={"name": body.name, "start": str(starts[0]), "end": str(ends[-1])},
    )  # fmt: skip
    db.commit()
    return {"id": year.id}


@router.patch("/periods/{period_id}")
def set_period(
    period_id: uuid.UUID, body: PeriodPatch, request: Request, s: Scope = Depends(in_company("manage_periods")),
    db: Session = Depends(get_db),
):  # fmt: skip
    p = db.scalar(
        select(FiscalPeriod).where(FiscalPeriod.id == period_id, FiscalPeriod.company_id == s.company.id).with_for_update()
    )
    if not p:
        raise fail(404, "not_found")
    before, p.is_closed = p.is_closed, body.is_closed
    audit.record(
        db, request, "period.close" if body.is_closed else "period.reopen", "period", p.id, user_id=s.user.id,
        company_id=s.company.id, before={"is_closed": before}, after={"is_closed": p.is_closed}, reason=body.reason,
    )  # fmt: skip
    db.commit()
    return period_out(p)


@router.get("/accounts")
def accounts(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    rows = list(db.scalars(select(Account).where(Account.company_id == s.company.id).order_by(Account.code)))
    above = {a.parent_code for a in rows}
    used = used_accounts(db, s.company.id)
    # An account that never carried an amount holds nothing up, so it is not reported as open
    open_ = lambda a: not (Class(a.type, a.section).complete or a.statement_line) and a.code not in above and (used is None or a.id in used)
    return [account_out(a) | {"unclassified": open_(a)} for a in rows]


def _check_parent(db: Session, s: Scope, code: str, parent: str | None) -> None:
    if not parent:
        return
    parents = dict(
        db.execute(select(Account.code, Account.parent_code).where(Account.company_id == s.company.id)).all()
    )
    if parent not in parents:
        raise fail(422, "parent_not_found")
    if in_cycle(code, parents | {code: parent}):
        raise fail(422, "parent_cycle")


@router.post("/accounts", status_code=201)
def add_account(
    body: AccountIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    data = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in body.model_dump().items()}
    c = _class(key) if (key := data.pop("class_")) else Class()
    data |= {"type": c.type, "section": c.section, "is_contra": bool(c.contra)}
    if not data["code"] or not (data["name_ar"] or data["name_en"]):
        raise fail(422, "name_required")
    if db.scalar(select(Account.id).where(Account.company_id == s.company.id, Account.code == data["code"])):
        raise fail(409, "code_taken")
    _check_parent(db, s, data["code"], data["parent_code"])
    a = Account(company_id=s.company.id, **data)
    db.add(a)
    db.flush()
    audit.record(
        db, request, "account.create", "account", a.id, user_id=s.user.id, company_id=s.company.id, after=data
    )
    db.commit()
    return account_out(a)


@router.patch("/accounts/{account_id}")
def edit_account(
    account_id: uuid.UUID, body: AccountPatch, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    a = db.scalar(select(Account).where(Account.id == account_id, Account.company_id == s.company.id))
    if not a:
        raise fail(404, "not_found")
    new = {k: (v.strip() or None) if isinstance(v, str) else v for k, v in body.model_dump(exclude_unset=True).items()}
    if new.get("is_active", True) is None:
        del new["is_active"]
    before = {k: getattr(a, k) for k in new}
    if "parent_code" in new:
        _check_parent(db, s, a.code, new["parent_code"])
    for k, v in new.items():
        setattr(a, k, v)
    if not (a.name_ar or a.name_en):
        raise fail(422, "name_required")
    audit.record(
        db, request, "account.update", "account", a.id, user_id=s.user.id, company_id=s.company.id,
        before={"code": a.code, **before}, after={"code": a.code, **new},
    )  # fmt: skip
    db.commit()
    return account_out(a)


@router.post("/accounts/classify")
def classify(
    body: ClassifyIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    found = list(
        db.scalars(select(Account).where(Account.company_id == s.company.id, Account.id.in_(body.account_ids)))
    )
    c = _class(body.class_)

    def target(a: Account) -> dict:
        """Naming only the type keeps a section and an offset mark that still belong to it."""
        same = a.type == c.type
        return {
            "type": c.type,
            "section": c.section or (a.section if same else None),
            "is_contra": bool(c.contra) if c.section else same and a.is_contra,
        }

    now = lambda a: {f: getattr(a, f) for f in ("type", "section", "is_contra")}
    changed = [a for a in found if now(a) != target(a)]
    if changed:
        audit.record(
            db, request, "account.classify", "account", None, user_id=s.user.id, company_id=s.company.id,
            before={a.code: now(a) for a in changed}, after={a.code: target(a) for a in changed},
        )  # fmt: skip
        for a in changed:
            for f, v in target(a).items():
                setattr(a, f, v)
        db.commit()
    return {"changed": len(changed)}


def tb_out(t: TrialBalance) -> dict:
    return {
        "id": t.id, "is_active": t.is_active, "posted_at": t.posted_at, "currency": t.currency,
        "movement_scope": t.movement_scope, "batch_id": t.batch_id, "filename": t.batch.file.filename,
        "sheet": t.batch.sheet, "period": period_out(t.period), "accounts": t.batch.summary["accounts"],
        "totals": t.batch.summary["totals"],
    }  # fmt: skip


_TB_LOAD = (joinedload(TrialBalance.period), joinedload(TrialBalance.batch).joinedload(ImportBatch.file))


@router.get("/trial-balances")
def trial_balances(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    q = (
        select(TrialBalance).options(*_TB_LOAD).join(TrialBalance.period)
        .where(TrialBalance.company_id == s.company.id)
        .order_by(FiscalPeriod.end_date.desc(), TrialBalance.posted_at.desc())
    )  # fmt: skip
    return [tb_out(t) for t in db.scalars(q)]


@router.get("/trial-balances/{tb_id}")
def trial_balance(tb_id: uuid.UUID, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    t = db.scalar(
        select(TrialBalance).options(*_TB_LOAD).where(TrialBalance.id == tb_id, TrialBalance.company_id == s.company.id)
    )
    if not t:
        raise fail(404, "not_found")
    lines = db.execute(
        select(TrialBalanceLine, Account)
        .join(Account, Account.id == TrialBalanceLine.account_id)
        .where(TrialBalanceLine.trial_balance_id == t.id)
        .order_by(Account.code)
    ).all()
    amounts = (
        "opening_debit", "opening_credit", "movement_debit", "movement_credit", "closing_debit", "closing_credit",
    )  # fmt: skip
    return tb_out(t) | {
        "lines": [
            {
                "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "type": a.type,
                "source_name": ln.source_name, "source_row_id": ln.source_row_id, "closing_derived": ln.closing_derived,
                **{f: money(getattr(ln, f)) for f in amounts},
            }
            for ln, a in lines
        ]
    }  # fmt: skip


@router.get("/overview")
def overview(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    cid = s.company.id
    count = lambda *where: db.scalar(select(func.count()).select_from(Account).where(Account.company_id == cid, *where))
    above = select(Account.parent_code).where(Account.company_id == cid, Account.parent_code.is_not(None))
    used = used_accounts(db, cid)
    open_ = and_(
        or_(Account.type.is_(None), and_(Account.type != "equity", Account.section.is_(None))), Account.code.not_in(above),
        Account.statement_line.is_(None), *([] if used is None else [Account.id.in_(used)]),
    )
    latest = db.scalar(
        select(TrialBalance).options(*_TB_LOAD).join(TrialBalance.period)
        .where(TrialBalance.company_id == cid, TrialBalance.is_active).order_by(FiscalPeriod.end_date.desc()).limit(1)
    )  # fmt: skip
    statuses = dict(
        db.execute(
            select(ImportBatch.status, func.count()).where(ImportBatch.company_id == cid).group_by(ImportBatch.status)
        ).all()
    )
    return {
        "accounts": count(), "unclassified": count(open_), "latest": latest and tb_out(latest),
        "waiting": statuses.get(BatchStatus.submitted, 0),
        "drafts": statuses.get(BatchStatus.draft, 0) + statuses.get(BatchStatus.uploaded, 0),
        "covered_periods": list(
            db.scalars(select(TrialBalance.period_id).where(TrialBalance.company_id == cid, TrialBalance.is_active))
        ),
    }  # fmt: skip


@router.get("/audit-log")
def audit_log(
    s: Scope = Depends(in_company("read_audit")), db: Session = Depends(get_db), before_id: int | None = None,
    q: str = "", limit: int = Query(50, ge=1, le=200),
):  # fmt: skip
    query = (
        select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.company_id == s.company.id).order_by(AuditLog.id.desc()).limit(limit)
    )  # fmt: skip
    if before_id:
        query = query.where(AuditLog.id < before_id)
    if q:
        query = query.where(or_(AuditLog.action.contains(q, autoescape=True), AuditLog.entity_id == q))
    return [
        {
            "id": e.id, "at": e.at, "user": name, "action": e.action, "entity": e.entity, "entity_id": e.entity_id,
            "before": e.before, "after": e.after, "reason": e.reason,
        }
        for e, name in db.execute(query)
    ]  # fmt: skip
