"""The company's logo and colours, and the record of reports taken out of the program as PDF or HTML."""

import hashlib
import logging
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import audit
from ..brand import Brand, brand_of, read_logo
from ..db import get_db
from ..engine import colours
from ..errors import fail
from ..models import CompanyBrand
from ..security import Scope, in_company

log = logging.getLogger("reports")
router = APIRouter(prefix="/api/companies/{company_id}", tags=["brand"])
MAX_LOGO = 5 * 1024 * 1024
Colour = Field(None, pattern="^#[0-9a-f]{6}$")


class ColoursIn(BaseModel):
    primary: str | None = Colour
    accent: str | None = Colour


class ReportIn(BaseModel):
    report: Literal["statements", "dashboard", "zakat", "doubtful_debts"]
    format: Literal["pdf", "html", "print"]
    start: date
    end: date
    page: str | None = Field(None, max_length=30_000_000)  # the finished page, for a PDF of it


@router.get("/brand")
def brand(s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    return brand_of(db, s.company.id).out()


def _save(db: Session, request: Request, s: Scope, new: Brand) -> dict:
    old = brand_of(db, s.company.id)
    say = lambda b: {"primary": b.primary, "accent": b.accent, "logo_sha256": b.logo and hashlib.sha256(b.logo).hexdigest()}
    row = db.get(CompanyBrand, s.company.id) or CompanyBrand(company_id=s.company.id)
    row.logo, row.primary, row.accent = new.logo, new.primary, new.accent
    db.add(row)
    audit.record(
        db, request, "company.brand", "company", s.company.id, user_id=s.user.id, company_id=s.company.id,
        before=say(old), after=say(new),
    )  # fmt: skip
    db.commit()
    return new.out()


@router.put("/brand/logo")
def set_logo(file: UploadFile, request: Request, s: Scope = Depends(in_company("brand")), db: Session = Depends(get_db)):
    """A new logo brings its own colours with it. They can be changed afterwards."""
    content = file.file.read(MAX_LOGO + 1)
    if len(content) > MAX_LOGO:
        raise fail(413, "logo_too_large", max=5)
    logo = read_logo(content)
    found = [*Brand(logo).out()["suggested"], None, None]
    return _save(db, request, s, Brand(logo, found[0], found[1]))


@router.put("/brand/colours")
def set_colours(body: ColoursIn, request: Request, s: Scope = Depends(in_company("brand")), db: Session = Depends(get_db)):
    return _save(db, request, s, Brand(brand_of(db, s.company.id).logo, body.primary, body.accent))


@router.delete("/brand")
def remove(request: Request, s: Scope = Depends(in_company("brand")), db: Session = Depends(get_db)):
    return _save(db, request, s, Brand())


@router.post("/brand/preview")
def preview(body: ColoursIn, _: Scope = Depends(in_company("brand"))):
    """The shades a choice of colours gives, before it is saved."""
    return colours.shades(body.primary, body.accent)


@router.post("/reports")
def report(body: ReportIn, request: Request, s: Scope = Depends(in_company("read")), db: Session = Depends(get_db)):
    """Record that a report left the program. The installed program turns the page into a PDF where it can; elsewhere the browser prints it."""
    content = None
    if body.format == "pdf":
        pdf = getattr(getattr(request.app.state, "host", None), "pdf", None)
        if not pdf or not body.page:
            raise fail(404, "not_found")
        try:
            content = pdf(body.page)
        except Exception:
            log.exception("no PDF")
            raise fail(503, "pdf_failed") from None
    audit.record(
        db, request, f"{'analysis' if body.report == 'dashboard' else body.report}.export", body.report, None,
        user_id=s.user.id, company_id=s.company.id, after={"start": str(body.start), "end": str(body.end), "format": body.format},
    )  # fmt: skip
    db.commit()
    return Response(content, media_type="application/pdf") if content else Response(status_code=204)
