"""First run, password recovery and starting over on a personal computer, where no administrator exists to do them.

Mounted only when FIN_DESKTOP is set; a hosted server never exposes these routes."""

import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..db import get_db
from ..errors import fail
from ..models import AuditLog, Base, Company, ImportBatch, ImportRow, Membership, Role, User
from ..security import (
    COOKIE,
    check_new_password,
    close_sessions,
    current_user,
    hash_password,
    system_admin,
    verify_password,
)
from .auth import profile, start_session

log = logging.getLogger("desktop")
router = APIRouter(prefix="/api/desktop", tags=["desktop"])

# No 0/O, 1/I/L or U, so a code copied by hand reads back correctly
ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"


class SetupIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    password: str
    company_ar: str = Field(min_length=1, max_length=200)
    company_en: str = Field(min_length=1, max_length=200)


class RecoverIn(BaseModel):
    email: str
    code: str
    new: str


def new_code(user: User) -> str:
    code = "".join(secrets.choice(ALPHABET) for _ in range(20))
    user.recovery_hash = hash_password(code)
    return "-".join(code[i : i + 5] for i in range(0, 20, 5))


@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {"needs_setup": db.scalar(select(User.id).limit(1)) is None}


@router.post("/setup", status_code=201)
def setup(body: SetupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    db.execute(text("SELECT pg_advisory_xact_lock(1)"))  # two submissions cannot both be first
    if db.scalar(select(User.id).limit(1)):
        raise fail(409, "already_set_up")
    check_new_password(body.password)
    email = body.email.lower()
    user = User(
        email=email, full_name=body.full_name, password_hash=hash_password(body.password), is_system_admin=True,
        must_change_password=False,
    )  # fmt: skip
    # One person works here, so a second approver would block every import. Administration can turn it on.
    company = Company(
        code="1", name_ar=body.company_ar, name_en=body.company_en, base_currency="SAR", require_separate_approver=False
    )
    db.add_all([user, company])
    db.flush()
    db.add(Membership(user_id=user.id, company_id=company.id, role=Role.financial_manager))
    code = new_code(user)
    audit.record(
        db, request, "user.create", "user", user.id, user_id=user.id, after={"email": email, "is_system_admin": True}
    )
    audit.record(
        db, request, "company.create", "company", company.id, user_id=user.id, company_id=company.id,
        after={"name_ar": body.company_ar, "name_en": body.company_en, "base_currency": "SAR",
               "require_separate_approver": False},
    )  # fmt: skip
    audit.record(
        db, request, "membership.set", "user", user.id, user_id=user.id, company_id=company.id,
        before={"role": None}, after={"role": Role.financial_manager},
    )  # fmt: skip
    start_session(db, request, response, user)
    db.commit()
    return {"me": profile(db, user), "recovery_code": code}


@router.post("/recover")
def recover(body: RecoverIn, request: Request, response: Response, db: Session = Depends(get_db)):
    """Trade the recovery code for a new password. Wrong codes count towards the same lockout as passwords."""
    cfg, now = get_settings(), datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == body.email.strip().lower()).with_for_update())
    code = "".join(c for c in body.code.upper() if c.isalnum())
    ok = verify_password(user.recovery_hash if user else None, code)
    locked = bool(user and user.locked_until and user.locked_until > now)
    if not ok or locked or not user.is_active:
        if user and not ok and not locked:
            user.failed_logins += 1
            if user.failed_logins >= cfg.max_failed_logins:
                user.locked_until, user.failed_logins = now + timedelta(minutes=cfg.lockout_minutes), 0
        who = user.id if user else None
        audit.record(db, request, "auth.recovery_failed", "user", who, user_id=who)
        db.commit()
        raise fail(401, "recovery_failed", minutes=cfg.lockout_minutes)
    check_new_password(body.new)
    user.password_hash, user.must_change_password = hash_password(body.new), False
    user.failed_logins, user.locked_until = 0, None
    close_sessions(db, user.id)
    fresh = new_code(user)  # each code works once
    audit.record(db, request, "auth.password_recovered", "user", user.id, user_id=user.id)
    start_session(db, request, response, user)
    db.commit()
    return {"me": profile(db, user), "recovery_code": fresh}


class CodeIn(BaseModel):
    current: str


@router.post("/recovery-code")
def replace_code(
    body: CodeIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if not verify_password(user.password_hash, body.current):
        raise fail(422, "current_password_wrong")
    code = new_code(user)
    audit.record(db, request, "auth.recovery_code_replaced", "user", user.id, user_id=user.id)
    db.commit()
    return {"recovery_code": code}


class ResetIn(BaseModel):
    password: str
    company_id: uuid.UUID | None = None  # None clears the whole program


KEPT = {Membership.__table__, AuditLog.__table__}  # who may open the company, and the record of what was done


@router.post("/reset")
def reset(
    body: ResetIn, request: Request, response: Response, user: User = Depends(system_admin), db: Session = Depends(get_db)
):
    """Empty one company, or return the program to its first run. A backup comes first, and without one nothing is cleared."""
    if not verify_password(user.password_hash, body.password):
        raise fail(422, "current_password_wrong")
    company = db.get(Company, body.company_id) if body.company_id else None
    if body.company_id and not company:
        raise fail(404, "not_found")
    try:
        backup = request.app.state.backup()
    except Exception:
        log.exception("no backup, so nothing was cleared")
        raise fail(503, "backup_failed") from None

    tables = [t for t in reversed(Base.metadata.sorted_tables) if company is None or (t not in KEPT and "company_id" in t.c)]
    db.execute(text("SET LOCAL lock_timeout = '20s'"))
    # Posted figures are protected against change by triggers. They are set aside for this transaction only
    guarded = [*tables, ImportRow.__table__] if company else tables
    for t in guarded:
        db.execute(text(f'ALTER TABLE "{t.name}" DISABLE TRIGGER USER'))
    for t in tables:
        if company and t.name == ImportBatch.__tablename__:
            batches = select(ImportBatch.id).where(ImportBatch.company_id == company.id)
            db.execute(delete(ImportRow).where(ImportRow.batch_id.in_(batches)))
        db.execute(t.delete().where(t.c.company_id == company.id) if company else t.delete())
    for t in guarded:
        db.execute(text(f'ALTER TABLE "{t.name}" ENABLE TRIGGER USER'))
    if company:
        audit.record(
            db, request, "company.reset", "company", company.id, user_id=user.id, company_id=company.id,
            after={"backup": backup},
        )  # fmt: skip
    else:
        response.delete_cookie(COOKIE)
    db.commit()
    log.info("cleared %s after backup %s", company.id if company else "everything", backup)
    return {"backup": backup}
