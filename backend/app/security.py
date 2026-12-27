import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, Request
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .errors import fail
from .models import Company, LoginSession, Membership, Role, User

COOKIE = "fin_session"
MIN_PASSWORD = 12
_hasher = PasswordHasher()
_DUMMY = _hasher.hash("timing-equaliser")

# What each role may do inside a company. The auditor and executives never write.
PERMISSIONS: dict[str, set[Role]] = {
    "read": set(Role),
    "read_imports": {Role.accountant, Role.financial_manager, Role.internal_auditor},
    "prepare": {Role.accountant, Role.financial_manager},
    "approve": {Role.financial_manager},
    "brand": {Role.financial_manager},
    "manage_periods": {Role.financial_manager},
    "read_audit": {Role.financial_manager, Role.internal_auditor},
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    try:
        return _hasher.verify(stored or _DUMMY, password) and stored is not None
    except (VerificationError, InvalidHashError):
        return False


def check_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise fail(422, "password_too_short", min=MIN_PASSWORD)


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_session(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now))
    db.add(
        LoginSession(
            token_hash=_digest(token), user_id=user.id, expires_at=now + timedelta(hours=get_settings().session_hours)
        )
    )
    return token


def close_sessions(db: Session, user_id: uuid.UUID, keep: str | None = None) -> None:
    q = delete(LoginSession).where(LoginSession.user_id == user_id)
    if keep:
        q = q.where(LoginSession.token_hash != _digest(keep))
    db.execute(q)


def close_session(db: Session, token: str) -> None:
    db.execute(delete(LoginSession).where(LoginSession.token_hash == _digest(token)))


def session_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    user = token and db.scalar(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == _digest(token), LoginSession.expires_at > datetime.now(UTC), User.is_active)
    )
    if not user:
        raise fail(401, "not_signed_in")
    return user


def current_user(user: User = Depends(session_user)) -> User:
    if user.must_change_password:
        raise fail(403, "must_change_password")
    return user


def system_admin(user: User = Depends(current_user)) -> User:
    if not user.is_system_admin:
        raise fail(403, "forbidden")
    return user


@dataclass(frozen=True)
class Scope:
    """A signed-in user acting inside one company. Every company query filters on `company.id`."""

    user: User
    company: Company
    role: Role


def in_company(permission: str):
    allowed = PERMISSIONS[permission]

    def dependency(
        company_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)
    ) -> Scope:
        found = db.execute(
            select(Company, Membership.role)
            .join(Membership, Membership.company_id == Company.id)
            .where(Company.id == company_id, Membership.user_id == user.id)
        ).first()
        if not found:  # same answer whether the company is missing or not theirs
            raise fail(404, "not_found")
        if found.role not in allowed:
            raise fail(403, "forbidden")
        return Scope(user, found.Company, Role(found.role))

    return dependency
