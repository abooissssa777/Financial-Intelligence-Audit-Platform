from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..db import get_db
from ..errors import fail
from ..models import Company, Membership, User
from ..security import (
    COOKIE,
    check_new_password,
    close_session,
    close_sessions,
    hash_password,
    open_session,
    session_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


class PasswordIn(BaseModel):
    current: str
    new: str


def start_session(db: Session, request: Request, response: Response, user: User) -> None:
    cfg = get_settings()
    token = open_session(db, user)
    audit.record(db, request, "auth.login", "user", user.id, user_id=user.id)
    response.set_cookie(
        COOKIE, token, max_age=cfg.session_hours * 3600, httponly=True, secure=cfg.cookie_secure, samesite="strict"
    )


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    cfg, now = get_settings(), datetime.now(UTC)
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    ok = verify_password(user.password_hash if user else None, body.password)
    locked = bool(user and user.locked_until and user.locked_until > now)
    if not ok or locked or not user.is_active:
        if user and not ok and not locked:
            user.failed_logins += 1
            if user.failed_logins >= cfg.max_failed_logins:
                user.locked_until, user.failed_logins = now + timedelta(minutes=cfg.lockout_minutes), 0
        audit.record(
            db, request, "auth.login_failed", "user", user.id if user else None, user_id=user.id if user else None
        )
        db.commit()
        # One answer for every cause, so the form does not reveal which accounts exist
        raise fail(401, "login_failed", minutes=cfg.lockout_minutes)
    user.failed_logins, user.locked_until = 0, None
    start_session(db, request, response, user)
    db.commit()
    return profile(db, user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    if token := request.cookies.get(COOKIE):
        close_session(db, token)
        db.commit()
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: User = Depends(session_user), db: Session = Depends(get_db)):
    return profile(db, user)


@router.post("/password")
def change_password(
    body: PasswordIn, request: Request, user: User = Depends(session_user), db: Session = Depends(get_db)
):
    if not verify_password(user.password_hash, body.current):
        raise fail(422, "current_password_wrong")
    check_new_password(body.new)
    if body.new == body.current:
        raise fail(422, "password_unchanged")
    user.password_hash, user.must_change_password = hash_password(body.new), False
    close_sessions(db, user.id, keep=request.cookies[COOKIE])
    audit.record(db, request, "auth.password_change", "user", user.id, user_id=user.id)
    db.commit()
    return profile(db, user)


def profile(db: Session, user: User) -> dict:
    rows = db.execute(
        select(Company, Membership.role)
        .join(Membership, Membership.company_id == Company.id)
        .where(Membership.user_id == user.id)
        .order_by(Company.code)
    ).all()
    return {
        "id": user.id, "email": user.email, "full_name": user.full_name, "is_system_admin": user.is_system_admin,
        "must_change_password": user.must_change_password,
        "companies": [
            {
                "id": c.id, "code": c.code, "name_ar": c.name_ar, "name_en": c.name_en,
                "currency": c.base_currency, "require_separate_approver": c.require_separate_approver, "role": role,
            }
            for c, role in rows
        ],
    }  # fmt: skip
