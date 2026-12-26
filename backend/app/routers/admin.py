import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from .. import audit
from ..db import get_db
from ..errors import fail
from ..models import Company, Membership, Role, User
from ..security import check_new_password, close_sessions, hash_password, system_admin

router = APIRouter(prefix="/api/admin", tags=["admin"])


class CompanyIn(BaseModel):
    code: str = Field(min_length=1, max_length=20)
    name_ar: str = Field(min_length=1, max_length=200)
    name_en: str = Field(min_length=1, max_length=200)
    base_currency: str = Field("SAR", pattern="^[A-Z]{3}$")
    balance_tolerance: Decimal = Field(Decimal("0.01"), ge=0, le=1)
    require_separate_approver: bool = True


class CompanyPatch(BaseModel):
    name_ar: str | None = Field(None, min_length=1, max_length=200)
    name_en: str | None = Field(None, min_length=1, max_length=200)
    balance_tolerance: Decimal | None = Field(None, ge=0, le=1)
    require_separate_approver: bool | None = None


class UserIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str
    is_system_admin: bool = False


class UserPatch(BaseModel):
    is_active: bool | None = None
    is_system_admin: bool | None = None
    password: str | None = None


class MembershipIn(BaseModel):
    role: Role | None  # None removes access


def company_out(c: Company) -> dict:
    return {
        "id": c.id, "code": c.code, "name_ar": c.name_ar, "name_en": c.name_en, "base_currency": c.base_currency,
        "balance_tolerance": format(c.balance_tolerance.normalize(), "f"),
        "require_separate_approver": c.require_separate_approver,
    }  # fmt: skip


def user_out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "full_name": u.full_name, "is_system_admin": u.is_system_admin,
        "is_active": u.is_active, "memberships": {str(m.company_id): m.role for m in u.memberships},
    }  # fmt: skip


@router.get("/companies")
def companies(_: User = Depends(system_admin), db: Session = Depends(get_db)):
    return [company_out(c) for c in db.scalars(select(Company).order_by(Company.code))]


@router.post("/companies", status_code=201)
def add_company(
    body: CompanyIn, request: Request, admin: User = Depends(system_admin), db: Session = Depends(get_db)
):
    if db.scalar(select(Company.id).where(Company.code == body.code)):
        raise fail(409, "code_taken")
    c = Company(**body.model_dump())
    db.add(c)
    db.flush()
    audit.record(
        db, request, "company.create", "company", c.id, user_id=admin.id, company_id=c.id, after=body.model_dump(mode="json")
    )
    db.commit()
    return company_out(c)


@router.patch("/companies/{company_id}")
def edit_company(
    company_id: uuid.UUID, body: CompanyPatch, request: Request, admin: User = Depends(system_admin),
    db: Session = Depends(get_db),
):  # fmt: skip
    c = db.get(Company, company_id)
    if not c:
        raise fail(404, "not_found")
    new = body.model_dump(exclude_none=True)
    before = {k: str(getattr(c, k)) for k in new}
    for k, v in new.items():
        setattr(c, k, v)
    audit.record(
        db, request, "company.update", "company", c.id, user_id=admin.id, company_id=c.id, before=before,
        after={k: str(v) for k, v in new.items()},
    )  # fmt: skip
    db.commit()
    return company_out(c)


@router.get("/users")
def users(_: User = Depends(system_admin), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).options(selectinload(User.memberships)).order_by(User.email))]


@router.post("/users", status_code=201)
def add_user(body: UserIn, request: Request, admin: User = Depends(system_admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise fail(409, "email_taken")
    check_new_password(body.password)
    u = User(
        email=email, full_name=body.full_name, password_hash=hash_password(body.password),
        is_system_admin=body.is_system_admin,
    )  # fmt: skip
    db.add(u)
    db.flush()
    audit.record(
        db, request, "user.create", "user", u.id, user_id=admin.id,
        after={"email": email, "is_system_admin": body.is_system_admin},
    )  # fmt: skip
    db.commit()
    return user_out(u)


@router.patch("/users/{user_id}")
def edit_user(
    user_id: uuid.UUID, body: UserPatch, request: Request, admin: User = Depends(system_admin),
    db: Session = Depends(get_db),
):  # fmt: skip
    u = db.get(User, user_id)
    if not u:
        raise fail(404, "not_found")
    if u.id == admin.id:  # an administrator cannot lock themselves out
        raise fail(409, "cannot_change_self")
    before = {"is_active": u.is_active, "is_system_admin": u.is_system_admin}
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.is_system_admin is not None:
        u.is_system_admin = body.is_system_admin
    if body.password is not None:
        check_new_password(body.password)
        u.password_hash, u.must_change_password = hash_password(body.password), True
        u.locked_until, u.failed_logins = None, 0
    if body.password is not None or not u.is_active:
        close_sessions(db, u.id)
    audit.record(
        db, request, "user.update", "user", u.id, user_id=admin.id, before=before,
        after={"is_active": u.is_active, "is_system_admin": u.is_system_admin, "password_reset": body.password is not None},
    )  # fmt: skip
    db.commit()
    return user_out(u)


@router.put("/users/{user_id}/companies/{company_id}")
def set_role(
    user_id: uuid.UUID, company_id: uuid.UUID, body: MembershipIn, request: Request,
    admin: User = Depends(system_admin), db: Session = Depends(get_db),
):  # fmt: skip
    if not db.get(User, user_id) or not db.get(Company, company_id):
        raise fail(404, "not_found")
    m = db.get(Membership, (user_id, company_id))
    before = {"role": m.role if m else None}
    if body.role is None:
        if m:
            db.delete(m)
    elif m:
        m.role = body.role
    else:
        db.add(Membership(user_id=user_id, company_id=company_id, role=body.role))
    audit.record(
        db, request, "membership.set", "user", user_id, user_id=admin.id, company_id=company_id, before=before,
        after={"role": body.role},
    )  # fmt: skip
    db.commit()
    return user_out(db.get(User, user_id))
