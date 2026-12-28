"""Zakat, the allowance for doubtful debts, and the order of the dashboard."""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, doubtful, zakat
from ..brand import brand_of
from ..db import get_db
from ..doubtful_file import doubtful_workbook
from ..engine import zakat as rules
from ..engine.numbers import money
from ..errors import fail
from ..models import Calculation, Company, DashboardLayout, User
from ..reporting import Books
from ..security import Scope, in_company
from ..statement_file import attachment
from ..zakat_file import zakat_workbook

router = APIRouter(prefix="/api/companies/{company_id}", tags=["calculations"])
Amount = Annotated[Decimal, Field(gt=0, max_digits=19, decimal_places=4)]
Percent = Annotated[Decimal, Field(ge=0, le=100, max_digits=7, decimal_places=4)]
Note = Annotated[str, Field(max_length=500)]
MODULES = {"zakat": zakat, "doubtful_debts": doubtful}


def _saved(db: Session, company_id: uuid.UUID, kind: str, end: date) -> Calculation | None:
    return db.scalar(select(Calculation).where(Calculation.company_id == company_id, Calculation.kind == kind, Calculation.as_of == end))


def _built(db: Session, s: Scope, kind: str, end: date) -> dict:
    row = _saved(db, s.company.id, kind, end)
    if (found := MODULES[kind].build(Books(db, s.company), end, row.inputs if row else {})) is None:
        raise fail(404, "no_statement_data")
    by = row and db.scalar(select(User.full_name).where(User.id == row.updated_by))
    return found | {"updated_by": by, "updated_at": row and row.updated_at}


def _save(db: Session, request: Request, s: Scope, kind: str, end: date, inputs: dict) -> None:
    db.scalar(select(Company.id).where(Company.id == s.company.id).with_for_update())  # one change at a time
    row = _saved(db, s.company.id, kind, end)
    before = row.inputs if row else {}
    if before == inputs:
        return
    if row:
        row.inputs, row.updated_by = inputs, s.user.id
    else:
        row = Calculation(id=uuid.uuid4(), company_id=s.company.id, kind=kind, as_of=end, inputs=inputs, updated_by=s.user.id)
        db.add(row)
        db.flush()
    changed = [k for k in {**before, **inputs} if before.get(k) != inputs.get(k)]
    only = lambda x: {"as_of": str(end)} | {k: x.get(k) for k in changed}
    audit.record(
        db, request, f"calculation.{kind}", "calculation", row.id, user_id=s.user.id, company_id=s.company.id, before=only(before), after=only(inputs),
    )  # fmt: skip


def _file(db: Session, request: Request, s: Scope, kind: str, found: dict, make, lang: str):
    if not found["final"]:
        raise fail(409, "calculation_open")
    name, content = make(s.company, found, lang, brand_of(db, s.company.id))
    audit.record(
        db, request, f"{kind}.export", "calculation", None, user_id=s.user.id, company_id=s.company.id,
        after={"end": str(found["end"]), "format": "xlsx"},
    )  # fmt: skip
    db.commit()
    return attachment(name, content)


# ---- zakat


class ItemIn(BaseModel):
    treatment: Literal["deduct", "keep", "equity", "long", "current"]
    part: Amount | None = None
    amount: Decimal = Field(max_digits=20, decimal_places=4)  # the balance the user saw: a different one asks again
    note: Note | None = None


class AdjustmentIn(BaseModel):
    label: str = Field(min_length=2, max_length=300)
    account: str | None = Field(None, max_length=50)
    effect: Literal["add", "less"]
    amount: Amount


class PartnerIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    share: Annotated[Decimal, Field(gt=0, le=100, max_digits=7, decimal_places=4)]
    saudi: bool


class ZakatIn(BaseModel):
    end: date
    items: dict[Annotated[str, Field(max_length=40)], ItemIn | None] = Field({}, max_length=60)  # None takes a confirmation back
    adjustments: list[AdjustmentIn] | None = Field(None, max_length=100)
    no_adjustments: bool | None = None
    partners: Literal["saudi"] | list[PartnerIn] | None = None


@router.get("/zakat/dates")
def zakat_dates(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return zakat.dates(Books(db, s.company))


@router.get("/zakat")
def read_zakat(end: date, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return _built(db, s, "zakat", end)


@router.put("/zakat")
def save_zakat(body: ZakatIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)):
    """Only what is sent changes, so confirming one row leaves the others as they are."""
    now = _built(db, s, "zakat", body.end)
    if now["blocked"]:
        raise fail(409, "statements_blocked", count=now["blocked"])
    row = _saved(db, s.company.id, "zakat", body.end)
    inputs = dict(row.inputs) if row else {}
    shown = {i["key"]: i for i in now["items"]}
    items = dict(inputs.get("items", {}))
    for key, x in body.items.items():
        if x is None:
            items.pop(key, None)
            continue
        if key not in shown or x.treatment not in rules.rule(key, Decimal(shown[key]["amount"])).options:
            raise fail(422, "zakat_treatment")
        if money(x.amount) != shown[key]["amount"]:
            raise fail(409, "zakat_amount_changed")
        if x.part is not None and (x.part > abs(x.amount) or x.treatment == shown[key]["nature"]):
            raise fail(422, "zakat_part")
        items[key] = {"treatment": x.treatment, "part": money(x.part), "amount": money(x.amount), "note": x.note or None}
    inputs["items"] = items
    if body.adjustments is not None:
        inputs["adjustments"] = [a.model_dump() | {"amount": money(a.amount)} for a in body.adjustments]
        inputs["no_adjustments"] = not body.adjustments and bool(body.no_adjustments)
    if body.partners is not None:
        if isinstance(body.partners, list) and sum(p.share for p in body.partners) != 100:
            raise fail(422, "zakat_shares")
        inputs["partners"] = body.partners if body.partners == "saudi" else [p.model_dump() | {"share": format(p.share.normalize(), "f")} for p in body.partners]
    _save(db, request, s, "zakat", body.end, inputs)
    db.commit()
    return _built(db, s, "zakat", body.end)


@router.get("/zakat/file")
def zakat_file(
    end: date, request: Request, lang: Literal["ar", "en"] = "ar", s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)
):
    return _file(db, request, s, "zakat", _built(db, s, "zakat", end), zakat_workbook, lang)


# ---- doubtful debts


class SpecificIn(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    rate: Percent
    note: str = Field(min_length=3, max_length=500)


class DoubtfulIn(BaseModel):
    end: date
    method: Literal["experience", "history"]
    rates: dict[Annotated[str, Field(max_length=20)], Percent | None] | None = Field(None, max_length=12)  # left out: as they were
    after_default: Percent | None = None
    forward: Annotated[Decimal, Field(ge=-100, le=1000, max_digits=8, decimal_places=4)] | None = None
    specific: list[SpecificIn] = Field([], max_length=500)
    source: Note | None = None  # where the rates come from


@router.get("/doubtful-debts/dates")
def doubtful_dates(s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    return doubtful.dates(Books(db, s.company))


@router.get("/doubtful-debts")
def read_doubtful(end: date, s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)):
    return _built(db, s, "doubtful_debts", end)


@router.put("/doubtful-debts")
def save_doubtful(body: DoubtfulIn, request: Request, s: Scope = Depends(in_company("prepare")), db: Session = Depends(get_db)):
    now = _built(db, s, "doubtful_debts", body.end)
    known = {b["key"] for b in now["bands"]}
    names = [x.name for x in body.specific]
    if set(body.rates or {}) - known or len(set(names)) != len(names) or set(names) - {c["name"] for c in now["customers"] if Decimal(c["balance"]) > 0}:
        raise fail(422, "doubtful_invalid")
    plain = lambda x: None if x is None else format(x.normalize(), "f")
    row = _saved(db, s.company.id, "doubtful_debts", body.end)
    before = row.inputs if row else {}
    # What belongs to the other method stays, so changing one's mind loses nothing
    inputs = before | {
        "method": body.method, "specific": [{"name": x.name, "rate": plain(x.rate), "note": x.note} for x in body.specific], "source": body.source or None,
    }  # fmt: skip
    if body.method == "experience":
        if body.rates is not None:
            inputs["rates"] = {k: plain(v) for k, v in body.rates.items() if v is not None}
    else:
        inputs |= {"after_default": plain(body.after_default), "forward": plain(body.forward)}
    _save(db, request, s, "doubtful_debts", body.end, inputs)
    db.commit()
    return _built(db, s, "doubtful_debts", body.end)


@router.get("/doubtful-debts/file")
def doubtful_file(
    end: date, request: Request, lang: Literal["ar", "en"] = "ar", s: Scope = Depends(in_company("read_imports")), db: Session = Depends(get_db)
):
    return _file(db, request, s, "doubtful_debts", _built(db, s, "doubtful_debts", end), doubtful_workbook, lang)


# ---- the order of the dashboard: a preference of one user, so it is not in the audit log


class LayoutIn(BaseModel):
    cards: list[Annotated[str, Field(pattern="^[a-z_]{1,40}$")]] = Field(max_length=40)  # none: back to the original order


@router.get("/dashboard-layout")
def layout(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    row = db.get(DashboardLayout, (s.user.id, s.company.id))
    return {"cards": row.cards if row else []}


@router.put("/dashboard-layout")
def set_layout(body: LayoutIn, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    row = db.get(DashboardLayout, (s.user.id, s.company.id))
    if body.cards and row:
        row.cards = body.cards
    elif body.cards:
        db.add(DashboardLayout(user_id=s.user.id, company_id=s.company.id, cards=body.cards))
    elif row:
        db.delete(row)
    db.commit()
    return {"cards": body.cards}
