"""Financial analysis of one period, for the analysis page and the dashboard."""

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from .. import approvals, audit
from ..analysis import build_analysis
from ..analysis_file import analysis_workbook
from ..brand import brand_of
from ..db import get_db
from ..engine.analysis import Method
from ..errors import fail
from ..reporting import Books
from ..security import PERMISSIONS, Scope, in_company
from ..statement_file import attachment

router = APIRouter(prefix="/api/companies/{company_id}/analysis", tags=["analysis"])


def _method(average: bool = True, annualise: bool = True) -> Method:
    return Method(average, annualise)


def _built(db: Session, s: Scope, start: date, end: date, method: Method) -> tuple[Books, dict]:
    books = Books(db, s.company)
    if (found := build_analysis(books, start, end, method, s.role in PERMISSIONS["read_imports"])) is None:
        raise fail(404, "no_statement_data")
    approval = None if found["blocked"] else approvals.state(db, books, start, end)
    return books, found | {"approval": approval, "final": found["final"] or approval == "approved"}


@router.get("")
def analysis(
    start: date, end: date, method: Method = Depends(_method), s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return _built(db, s, start, end, method)[1]


@router.get("/file")
def analysis_file(
    start: date, end: date, request: Request, lang: Literal["ar", "en"] = "ar", method: Method = Depends(_method),
    s: Scope = Depends(in_company("read")), db: Session = Depends(get_db),
):  # fmt: skip
    books, found = _built(db, s, start, end, method)
    if found["blocked"]:
        raise fail(409, "statements_blocked", count=len(found["unmapped"]))
    name, content = analysis_workbook(books.company, found, lang, brand_of(db, s.company.id))
    audit.record(
        db, request, "analysis.export", "analysis", None, user_id=s.user.id, company_id=s.company.id,
        after={"start": str(start), "end": str(end), "average": method.average, "annualise": method.annualise},
    )  # fmt: skip
    db.commit()
    return attachment(name, content)
