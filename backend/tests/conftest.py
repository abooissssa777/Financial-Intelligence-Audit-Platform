import os
from pathlib import Path

URL = os.environ.get("FIN_TEST_DATABASE_URL", "postgresql+psycopg://fin@localhost:5544/fin_test")
assert "test" in URL.rsplit("/", 1)[-1], "tests erase the database; its name must contain 'test'"
os.environ |= {"FIN_DATABASE_URL": URL, "FIN_COOKIE_SECURE": "false", "FIN_ENVIRONMENT": "production"}

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from alembic import command
from app.db import get_engine, new_session
from app.main import app
from app.models import Company, Membership, User
from app.security import hash_password

PASSWORD = "correct horse battery"
_HASH = hash_password(PASSWORD)
BACKEND = Path(__file__).parents[1]


@pytest.fixture
def database():
    with get_engine().begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(BACKEND / "alembic.ini")
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")
    yield


class Api:
    """A signed-in browser for one user."""

    def __init__(self, email: str, password: str = PASSWORD):
        self.http = TestClient(app, headers={"X-Requested-With": "fin"})
        self.login = self.http.post("/api/auth/login", json={"email": email, "password": password})

    def __call__(self, method: str, path: str, expect: int = 200, **kw):
        r = self.http.request(method, f"/api{path}", **kw)
        assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text[:600]}"
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else r


@pytest.fixture
def world(database):
    """Two companies. `a` has one user per role; `outsider` manages only company `b`."""
    with new_session() as db:
        a = Company(code="A", name_ar="النخيل", name_en="Palm")
        b = Company(code="B", name_ar="الواحة", name_en="Oasis")
        db.add_all([a, b])
        db.flush()
        for name, company, role in [
            ("acc", a, "accountant"), ("mgr", a, "financial_manager"), ("aud", a, "internal_auditor"),
            ("exe", a, "executive"), ("outsider", b, "financial_manager"), ("admin", None, None),
        ]:  # fmt: skip
            u = User(
                email=f"{name}@x.sa", full_name=name, password_hash=_HASH, must_change_password=False,
                is_system_admin=name == "admin",
            )  # fmt: skip
            db.add(u)
            db.flush()
            if company:
                db.add(Membership(user_id=u.id, company_id=company.id, role=role))
        db.commit()
        ids = {"a": str(a.id), "b": str(b.id)}
    users = {n: Api(f"{n}@x.sa") for n in ("acc", "mgr", "aud", "exe", "outsider", "admin")}
    return type("World", (), ids | users | {"path": f"/companies/{ids['a']}"})
