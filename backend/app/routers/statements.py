"""Account mapping, financial statements, partner placement and documented presentation entries."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import audit
from ..db import get_db
from ..engine import partners
from ..engine.lines import LINES, allowed, differs
from ..engine.numbers import money
from ..errors import fail
from ..models import (
    Account,
    FiscalYear,
    PartnerPlacement,
    StatementEntry,
    TrialBalance,
    TrialBalanceLine,
    User,
)
from ..reporting import Books, build, entry_out, suggested_line
from ..security import Scope, in_company
from ..statement_file import workbook

router = APIRouter(prefix="/api/companies/{company_id}", tags=["statements"])
Kind = Literal["customer_balances", "supplier_balances"]

Compare = Literal["year_end", "last_year"]


class LinesIn(BaseModel):
    lines: dict[uuid.UUID, str | None] = Field(min_length=1, max_length=10000)


class PlacementIn(BaseModel):
    kind: Kind
    names: list[str] = Field(min_length=1, max_length=5000)
    line: str


class EntryIn(BaseModel):
    kind: Literal["reclass", "dividends", "prior_year", "capitalised"]
    as_of: date
    amount: Decimal = Field(max_digits=19, decimal_places=4)
    from_line: str | None = None
    to_line: str | None = None
    reason: str = Field(min_length=3, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.get("/statement-lines")
def statement_lines(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    """Every account that can carry an amount, with its confirmed line or a suggestion."""
    accounts = list(db.scalars(select(Account).where(Account.company_id == s.company.id).order_by(Account.code)))
    above = {a.parent_code for a in accounts}
    carried = select(TrialBalanceLine.account_id).join(TrialBalance, TrialBalance.id == TrialBalanceLine.trial_balance_id).where(
        TrialBalance.company_id == s.company.id, TrialBalance.is_active,
        (func.coalesce(TrialBalanceLine.opening_debit, 0) != 0) | (func.coalesce(TrialBalanceLine.opening_credit, 0) != 0)
        | (func.coalesce(TrialBalanceLine.movement_debit, 0) != 0) | (func.coalesce(TrialBalanceLine.movement_credit, 0) != 0)
        | (TrialBalanceLine.closing_debit != 0) | (TrialBalanceLine.closing_credit != 0),
    )  # fmt: skip
    used = set(db.scalars(carried))
    out = []
    for a in accounts:
        if a.code in above and a.id not in used:
            continue
        suggestion = None if a.statement_line else suggested_line(a)
        line = a.statement_line or suggestion
        out.append({
            "id": a.id, "code": a.code, "name_ar": a.name_ar, "name_en": a.name_en, "type": a.type, "section": a.section,
            "group_name": a.group_name, "line": a.statement_line, "suggested": suggestion, "used": a.id in used,
            "differs": bool(line) and differs(line, a.type, a.section),
        })  # fmt: skip
    return {
        "lines": [{"code": x.code, "block": x.block, "ar": x.ar, "en": x.en} for x in LINES.values()],
        "accounts": out,
    }


@router.put("/statement-lines")
def set_lines(
    body: LinesIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    found = {
        a.id: a
        for a in db.scalars(select(Account).where(Account.company_id == s.company.id, Account.id.in_(body.lines)))
    }
    if len(found) != len(body.lines):
        raise fail(404, "not_found")
    changed = []
    for i, line in body.lines.items():
        a = found[i]
        if line is not None and not allowed(line, a.type):
            raise fail(422, "line_not_allowed", code=a.code)
        if a.statement_line != line:
            changed.append((a, a.statement_line, line))
    if changed:
        audit.record(
            db, request, "account.map", "account", None, user_id=s.user.id, company_id=s.company.id,
            before={a.code: old for a, old, _ in changed}, after={a.code: new for a, _, new in changed},
        )  # fmt: skip
        for a, _, line in changed:
            a.statement_line = line
        db.commit()
    return {"changed": len(changed)}


@router.get("/statements/periods")
def periods(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return Books(db, s.company).options()


def _built(db: Session, s: Scope, start: date, end: date, compare: str) -> tuple[Books, dict]:
    books = Books(db, s.company)
    if (report := build(books, start, end, compare)) is None:
        raise fail(404, "no_statement_data")
    return books, report


@router.get("/statements")
def statements(
    start: date, end: date, compare: Compare = "year_end", s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return _built(db, s, start, end, compare)[1]


@router.get("/statements/file")
def statements_file(
    start: date, end: date, request: Request, lang: Literal["ar", "en"] = "ar", compare: Compare = "year_end",
    s: Scope = Depends(in_company("read")),
    db: Session = Depends(get_db),
):  # fmt: skip
    books, report = _built(db, s, start, end, compare)
    if report["blocked"]:
        raise fail(409, "statements_blocked", count=len(report["unmapped"]))
    name, content = workbook(books, report, lang)
    audit.record(
        db, request, "statements.export", "statements", None, user_id=s.user.id, company_id=s.company.id,
        after={"start": str(start), "end": str(end), "final": report["final"]},
    )  # fmt: skip
    db.commit()
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


@router.get("/partner-balances")
def partner_balances(
    kind: Kind, end: date, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)
):
    """Partners whose balance is on the opposite side, with where each one is shown."""
    books = Books(db, s.company)
    detail = books.partners.get((kind, end))
    names = [n for n, _, _ in detail.lines] if detail else []
    default, *_ = partners.OPPOSITE[kind]
    out = []
    for name, balance, row in detail.lines if detail else []:
        if books.is_opposite(kind, balance):
            chosen = books.placements.get((kind, name))
            tax = kind == "supplier_balances" and partners.is_tax_authority(name)
            out.append({
                "name": name, "balance": money(balance), "line": chosen or default, "confirmed": chosen is not None,
                "suggested": "tax_receivable" if tax and not chosen else None,
                "batch_id": detail.batch_id, "source_row_id": row,
            })  # fmt: skip
    return {
        "available": detail is not None, "count": len(names), "opposite": out,
        "choices": [{"code": c, "ar": LINES[c].ar, "en": LINES[c].en} for c in partners.OPPOSITE[kind]],
    }  # fmt: skip


@router.put("/partner-balances/placement")
def place(
    body: PlacementIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    if body.line not in partners.OPPOSITE[body.kind]:
        raise fail(422, "line_not_allowed", code=body.line)
    before = {}
    for name in dict.fromkeys(body.names):
        p = db.get(PartnerPlacement, (s.company.id, body.kind, name))
        before[name] = p and p.line
        if p:
            p.line = body.line
        else:
            db.add(PartnerPlacement(company_id=s.company.id, kind=body.kind, name=name, line=body.line))
    audit.record(
        db, request, "partner.place", "partner", body.kind, user_id=s.user.id, company_id=s.company.id,
        before=before, after=dict.fromkeys(before, body.line),
    )  # fmt: skip
    db.commit()
    return {"changed": len(before)}


@router.get("/statement-entries")
def entries(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    q = (
        select(StatementEntry, User.full_name).join(User, User.id == StatementEntry.created_by)
        .where(StatementEntry.company_id == s.company.id).order_by(StatementEntry.created_at.desc())
    )  # fmt: skip
    return [
        entry_out(e) | {"created_by": name, "created_at": e.created_at, "cancelled_at": e.cancelled_at}
        for e, name in db.execute(q)
    ]


@router.post("/statement-entries", status_code=201)
def add_entry(
    body: EntryIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    if not body.amount:
        raise fail(422, "entry_amount")
    if body.kind == "reclass":
        # Only between rows of the financial position. Equity and cash have their own explanations
        for line in (body.from_line, body.to_line):
            if line not in LINES or LINES[line].block in ("profit_or_loss", "equity") or line == "cash":
                raise fail(422, "entry_lines")
        if body.from_line == body.to_line or body.amount < 0:
            raise fail(422, "entry_lines" if body.amount > 0 else "entry_amount")
    elif body.from_line or body.to_line:
        raise fail(422, "entry_lines")
    elif body.amount < 0 and body.kind != "prior_year":
        raise fail(422, "entry_amount")
    within = db.scalar(
        select(FiscalYear.id).where(
            FiscalYear.company_id == s.company.id, FiscalYear.start_date <= body.as_of, FiscalYear.end_date >= body.as_of
        )
    )
    # A comparative position is dated the day before the first year, so a reclassification may be too
    if not within and body.kind != "reclass":
        raise fail(422, "entry_date")
    e = StatementEntry(id=uuid.uuid4(), company_id=s.company.id, created_by=s.user.id, **body.model_dump())
    db.add(e)
    db.flush()
    audit.record(
        db, request, "statement_entry.create", "statement_entry", e.id, user_id=s.user.id, company_id=s.company.id,
        after=body.model_dump(mode="json"), reason=body.reason,
    )  # fmt: skip
    db.commit()
    return entry_out(e)


@router.post("/statement-entries/{entry_id}/cancel")
def cancel_entry(
    entry_id: uuid.UUID, body: ReasonIn, request: Request, s: Scope = Depends(in_company("prepare")),
    db: Session = Depends(get_db),
):  # fmt: skip
    e = db.scalar(
        select(StatementEntry).where(StatementEntry.id == entry_id, StatementEntry.company_id == s.company.id).with_for_update()
    )
    if not e:
        raise fail(404, "not_found")
    if e.cancelled_at:
        raise fail(409, "entry_cancelled")
    e.cancelled_at, e.cancelled_by = datetime.now(UTC), s.user.id
    audit.record(
        db, request, "statement_entry.cancel", "statement_entry", e.id, user_id=s.user.id, company_id=s.company.id,
        before=entry_out(e) | {"as_of": str(e.as_of)}, reason=body.reason,
    )  # fmt: skip
    db.commit()
    return entry_out(e)
