"""Account mapping, financial statements, partner placement and documented presentation entries."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import approvals, audit, doubtful
from ..audit_file import workbook
from ..brand import brand_of
from ..db import get_db
from ..engine import partners
from ..engine.classes import Class
from ..engine.lines import LINES, allowed, line_list, placed
from ..engine.numbers import money
from ..engine.statements import FLOW_KINDS, NON_CASH
from ..errors import fail
from ..models import (
    Account,
    Company,
    FiscalYear,
    PartnerPlacement,
    StatementApproval,
    StatementEntry,
    User,
)
from ..reporting import (
    NOT_CASH,
    OTHER_SIDE,
    OWED_LINES,
    Books,
    build,
    columns,
    entry_out,
    placements,
    used_accounts,
    with_changes,
)
from ..security import Scope, in_company
from ..statement_file import attachment, file_name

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
    kind: Literal["reclass", "dividends", "prior_year", "capitalised", "non_cash"]
    as_of: date
    amount: Decimal = Field(max_digits=19, decimal_places=4)
    from_line: str | None = None
    to_line: str | None = None
    gross: bool = False  # reclass: balances on the wrong side of a line, shown on the side they belong to
    reason: str = Field(min_length=3, max_length=500)


class AnswerIn(BaseModel):
    kind: Literal["asset_payables", "asset_receivables", "asset_financed", "loans_received", "lease_due", "loans_due", "interest_payables"]
    starts: date | None = None  # for an amount of a period
    as_of: date
    amount: Decimal | None = Field(ge=0, max_digits=19, decimal_places=4)  # 0 is "none"; null takes the answer back
    line: str | None = None


class AnswersIn(BaseModel):
    answers: list[AnswerIn] = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=3, max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


@router.get("/statement-lines")
def statement_lines(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    """Every account that can carry an amount, with its confirmed line or a suggestion."""
    accounts = list(db.scalars(select(Account).where(Account.company_id == s.company.id).order_by(Account.code)))
    used = used_accounts(db, s.company.id)  # before the first trial balance nobody knows, so every account is shown
    return {"lines": line_list(), "trial_balance": used is not None, "accounts": [p | {"used": used is None or p["id"] in used} for p in placements(accounts)]}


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
    changed, classed = [], []
    for i, line in body.lines.items():
        a = found[i]
        if line is not None and not allowed(line, a.type):
            raise fail(422, "line_not_allowed", code=a.code)
        if a.statement_line != line:
            changed.append((a, a.statement_line, line))
        now = Class(a.type, a.section, a.is_contra or None)
        if line and (full := now.fill(Class(*placed(line)))) != now:  # the line says what the chart left open
            classed.append((a, now.key, full))
    log = lambda action, before, after: audit.record(
        db, request, action, "account", None, user_id=s.user.id, company_id=s.company.id, before=before, after=after,
    )  # fmt: skip
    if changed:
        log("account.map", {a.code: old for a, old, _ in changed}, {a.code: new for a, _, new in changed})
    if classed:
        log("account.classify", {a.code: old for a, old, _ in classed}, {a.code: c.key for a, _, c in classed})
    for a, _, line in changed:
        a.statement_line = line
    for a, _, c in classed:
        a.type, a.section, a.is_contra = c.type, c.section, bool(c.contra)
    db.commit()
    return {"changed": len(changed)}


@router.get("/statements/periods")
def periods(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    approved = db.execute(
        select(StatementApproval.starts, StatementApproval.as_of)
        .where(StatementApproval.company_id == s.company.id, StatementApproval.cancelled_at.is_(None))
    )  # fmt: skip
    return Books(db, s.company).options(frozenset((a, b) for a, b in approved))


def _built(db: Session, s: Scope, start: date, end: date, compare: str, every_line: bool = False) -> tuple[Books, dict]:
    books = Books(db, s.company)
    if (report := build(books, start, end, compare, every_line)) is None:
        raise fail(404, "no_statement_data")
    return books, report


@router.get("/statements")
def statements(
    start: date, end: date, compare: Compare = "year_end", live: bool = False, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db),
):  # fmt: skip
    """The statements of a period: as approved once they are, whatever comparison is asked for, and from the books until then.

    `live`: from the books in any case, for the accounts behind the analysis and the dashboard.
    """
    if not live and (a := approvals.active(db, s.company.id, start, end)):
        return with_changes(approvals.approved_report(db, Books(db, s.company), a))
    return with_changes(_built(db, s, start, end, compare)[1])


class ApprovalIn(BaseModel):
    start: date
    end: date
    compare: Compare = "year_end"
    accept_points: bool = False  # the approver has seen the points that remain
    note: str | None = Field(None, max_length=500)


@router.post("/statements/approval", status_code=201)
def approve(body: ApprovalIn, request: Request, s: Scope = Depends(in_company("approve")), db: Session = Depends(get_db)):
    """Fix the statements of a period as they stand: the page and the files show these figures until the approval is undone."""
    db.scalar(select(Company.id).where(Company.id == s.company.id).with_for_update())
    if approvals.active(db, s.company.id, body.start, body.end):
        raise fail(409, "already_approved")
    books, report = _built(db, s, body.start, body.end, body.compare)
    if report["blocked"]:
        raise fail(409, "statements_blocked", count=len(report["unmapped"]))
    if s.company.require_separate_approver and s.user.id in approvals.preparers(db, books, body.start, body.end):
        raise fail(403, "separate_approver_required")
    if any(i["severity"] == "error" for i in report["issues"]):
        raise fail(409, "approval_errors")
    points = [i for i in report["issues"] if i["severity"] == "warning"]
    if points and not body.accept_points:
        raise fail(409, "approval_points", count=len(points))
    now = datetime.now(UTC)
    full = build(books, body.start, body.end, body.compare, every_line=True) | {"approval": {"by": s.user.full_name, "at": now}}
    shown, brand = columns(books, body.start, body.end, body.compare), brand_of(db, s.company.id)
    aged = doubtful.for_statements(db, books, body.end, shown.other_day)
    files = {lang: workbook(books, shown, full, lang, brand, aged)[1] for lang in ("ar", "en")}
    a = StatementApproval(
        id=uuid.uuid4(), company_id=s.company.id, starts=body.start, as_of=body.end, compare=body.compare, report=jsonable_encoder(report),
        file_ar=files["ar"], file_en=files["en"], sources=approvals.sources(books, body.start, body.end), note=body.note or None,
        approved_by=s.user.id, approved_at=now,
    )  # fmt: skip
    db.add(a)
    totals = {
        key: next((r["values"][0] for r in report["statements"][sheet]["rows"] if r["key"] == key), None)
        for sheet, key in (("position", "total_assets"), ("position", "total_equity"), ("profit", "net_profit"))
    }
    audit.record(
        db, request, "statements.approve", "statement_approval", a.id, user_id=s.user.id, company_id=s.company.id, reason=body.note or None,
        after={"start": str(body.start), "end": str(body.end), "compare": body.compare, "totals": totals, "points": [i["code"] for i in points]},
    )  # fmt: skip
    db.commit()
    return approvals.out(db, a)


@router.post("/statements/approval/{approval_id}/undo")
def undo_approval(
    approval_id: uuid.UUID, body: ReasonIn, request: Request, s: Scope = Depends(in_company("approve")), db: Session = Depends(get_db)
):
    a = db.scalar(select(StatementApproval).where(StatementApproval.id == approval_id, StatementApproval.company_id == s.company.id).with_for_update())
    if not a:
        raise fail(404, "not_found")
    if a.cancelled_at:
        raise fail(409, "approval_undone")
    a.cancelled_at, a.cancelled_by, a.cancel_reason = datetime.now(UTC), s.user.id, body.reason
    audit.record(
        db, request, "statements.undo_approval", "statement_approval", a.id, user_id=s.user.id, company_id=s.company.id, reason=body.reason,
        before={"start": str(a.starts), "end": str(a.as_of), "approved_by": str(a.approved_by), "approved_at": a.approved_at.isoformat()},
    )  # fmt: skip
    db.commit()
    return {"ok": True}


@router.get("/statements/file")
def statements_file(
    start: date, end: date, request: Request, lang: Literal["ar", "en"] = "ar", compare: Compare = "year_end",
    s: Scope = Depends(in_company("read")),
    db: Session = Depends(get_db),
):  # fmt: skip
    if a := approvals.active(db, s.company.id, start, end):
        name, content, final = file_name(end, lang), a.file_ar if lang == "ar" else a.file_en, True
    else:
        books, report = _built(db, s, start, end, compare, every_line=True)  # an auditor's adjustment may fill any of them
        if report["blocked"]:
            raise fail(409, "statements_blocked", count=len(report["unmapped"]))
        shown = columns(books, start, end, compare)
        aged = doubtful.for_statements(db, books, end, shown.other_day)
        name, content = workbook(books, shown, report, lang, brand_of(db, s.company.id), aged)
        final = report["final"]
    audit.record(
        db, request, "statements.export", "statements", None, user_id=s.user.id, company_id=s.company.id,
        after={"start": str(start), "end": str(end), "final": final, "approved": a is not None},
    )  # fmt: skip
    db.commit()
    return attachment(name, content)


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
        if body.gross and OTHER_SIDE.get(body.from_line) != body.to_line:
            raise fail(422, "entry_lines")
    elif body.gross:
        raise fail(422, "entry_lines")
    elif body.kind == NON_CASH:
        if any(x not in LINES or LINES[x].block == "profit_or_loss" or x in NOT_CASH for x in (body.from_line, body.to_line)) or body.from_line == body.to_line:
            raise fail(422, "non_cash_lines")
        if body.amount < 0:
            raise fail(422, "entry_amount")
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
    e = StatementEntry(id=uuid.uuid4(), company_id=s.company.id, created_by=s.user.id, **body.model_dump(exclude={"gross"}))
    if body.gross:  # both rows grow, where moving an amount makes one of them smaller
        e.amount = -body.amount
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


@router.put("/statement-answers")
def answer(
    body: AnswersIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)
):
    """What balances cannot say: amounts owed for assets, loans received, parts due within a year.

    A new answer cancels the one before it for the same date or period, and both stay on record.
    """
    db.scalar(select(Company.id).where(Company.id == s.company.id).with_for_update())  # one answer at a time
    changed = 0
    for a in body.answers:
        if (a.kind in FLOW_KINDS) != (a.starts is not None) or (a.starts and a.starts > a.as_of):
            raise fail(422, "entry_date")
        if a.amount is None or a.kind not in OWED_LINES:
            line = None
        elif (line := a.line) not in OWED_LINES[a.kind]:
            raise fail(422, "line_not_allowed", code=a.line)
        old = db.scalar(
            select(StatementEntry).where(
                StatementEntry.company_id == s.company.id, StatementEntry.kind == a.kind, StatementEntry.as_of == a.as_of,
                StatementEntry.starts.is_not_distinct_from(a.starts), StatementEntry.cancelled_at.is_(None),
            )
        )  # fmt: skip
        if old and (old.amount, old.from_line) == (a.amount, line) or not old and a.amount is None:
            continue
        changed += 1
        if old:
            old.cancelled_at, old.cancelled_by = datetime.now(UTC), s.user.id
            audit.record(
                db, request, "statement_entry.cancel", "statement_entry", old.id, user_id=s.user.id, company_id=s.company.id,
                before=jsonable_encoder(entry_out(old)), reason=body.reason,
            )  # fmt: skip
        if a.amount is not None:
            e = StatementEntry(
                id=uuid.uuid4(), company_id=s.company.id, created_by=s.user.id, kind=a.kind, starts=a.starts, as_of=a.as_of,
                amount=a.amount, from_line=line, reason=body.reason,
            )  # fmt: skip
            db.add(e)
            audit.record(
                db, request, "statement_entry.create", "statement_entry", e.id, user_id=s.user.id, company_id=s.company.id,
                after=a.model_dump(mode="json"), reason=body.reason,
            )  # fmt: skip
        db.flush()
    db.commit()
    return {"changed": changed}
