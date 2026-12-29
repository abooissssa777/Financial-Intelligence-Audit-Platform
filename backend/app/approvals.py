"""Approved statements: their figures stay as they stood, and what they rest on stays posted until the approval is undone."""

import uuid
from datetime import date

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from .errors import fail
from .models import ImportBatch, StatementApproval, User
from .reporting import DAY, Books, _year_back, build


def active(db: Session, company_id: uuid.UUID, start: date, end: date) -> StatementApproval | None:
    return db.scalar(
        select(StatementApproval).where(
            StatementApproval.company_id == company_id, StatementApproval.starts == start, StatementApproval.as_of == end,
            StatementApproval.cancelled_at.is_(None),
        )
    )  # fmt: skip


def refuse_when_approved(db: Session, company_id: uuid.UUID, batch_id: uuid.UUID) -> None:
    """Posted balances behind approved statements stay as they are until that approval is undone."""
    found = db.scalar(
        select(StatementApproval).where(
            StatementApproval.company_id == company_id, StatementApproval.cancelled_at.is_(None),
            StatementApproval.sources.contains([str(batch_id)]),
        ).order_by(StatementApproval.as_of).limit(1)
    )  # fmt: skip
    if found:
        raise fail(409, "statements_approved", start=str(found.starts), end=str(found.as_of))


def sources(books: Books, start: date, end: date) -> list[str]:
    """The imports that the statements of a period and their comparatives can draw on."""
    first = _year_back(start - DAY)
    dated = [(t.ends, t.batch_id) for t in books.tbs.values()] + [(day, p.batch_id) for (_, day), p in books.partners.items()]
    dated += [(day, a.batch_id) for day, a in books.ageing.items()]
    return [str(b) for day, b in dated if first <= day <= end]


def preparers(db: Session, books: Books, start: date, end: date) -> set[uuid.UUID]:
    """Who prepared the statements of a period: the imports behind them, and the explanations and answers in them."""
    found = {e.created_by for e in books.entries if _year_back(start - DAY) <= e.as_of <= end}
    batches = [uuid.UUID(b) for b in sources(books, start, end)]
    for made, submitted in db.execute(select(ImportBatch.created_by, ImportBatch.submitted_by).where(ImportBatch.id.in_(batches))):
        found |= {made, submitted}
    return found - {None}


def out(db: Session, a: StatementApproval) -> dict:
    return {"id": a.id, "by": db.scalar(select(User.full_name).where(User.id == a.approved_by)), "at": a.approved_at, "note": a.note, "compare": a.compare}


def approved_report(db: Session, books: Books, a: StatementApproval) -> dict:
    """The report as approved, with whether the books would give something else today."""
    now = build(books, a.starts, a.as_of, a.compare)
    same = now is not None and not now["blocked"] and jsonable_encoder(now["statements"]) == a.report["statements"]
    return a.report | {"approval": out(db, a) | {"changed": not same}}


def state(db: Session, books: Books, start: date, end: date) -> str | None:
    """Approved, or changed when the books have moved on since. None: the statements are not approved."""
    a = active(db, books.company.id, start, end)
    return a and ("changed" if approved_report(db, books, a)["approval"]["changed"] else "approved")
