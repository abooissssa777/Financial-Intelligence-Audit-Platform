"""The routes and guards that exist only in the installed program."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import main
from app.config import get_settings
from app.db import get_engine
from app.models import Base
from app.routers import desktop

from .conftest import PASSWORD
from .test_flow import map_file, post_chart, ready, upload, year
from .test_statements import CHOICES, confirm_lines, ledger

SETUP = {"full_name": "محمد", "email": "Me@x.sa", "password": PASSWORD, "company_ar": "النخيل", "company_en": "Palm"}


@pytest.fixture
def local(database, monkeypatch, tmp_path):
    """The application as launcher.py builds it."""
    import importlib

    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<p>home</p>")
    (tmp_path / "assets" / "a.js").write_text("1")
    (tmp_path.parent / "secret.txt").write_text("secret")
    monkeypatch.setenv("FIN_DESKTOP", "true")
    monkeypatch.setenv("FIN_STATIC_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield TestClient(importlib.reload(main).app, base_url="http://127.0.0.1", headers={"X-Requested-With": "fin"})
    monkeypatch.undo()
    get_settings.cache_clear()
    importlib.reload(main)


def test_setup_once_then_work(local):
    assert local.get("/api/desktop/status").json() == {"needs_setup": True}
    assert local.post("/api/desktop/setup", json=SETUP | {"password": "short"}).status_code == 422
    r = local.post("/api/desktop/setup", json=SETUP)
    assert r.status_code == 201, r.text
    company = r.json()["me"]["companies"][0]
    assert (company["role"], company["require_separate_approver"]) == ("financial_manager", False)
    assert local.get("/api/auth/me").json()["email"] == "me@x.sa"
    assert local.get("/api/desktop/status").json() == {"needs_setup": False}
    again = local.post("/api/desktop/setup", json=SETUP | {"email": "other@x.sa"})
    assert again.status_code == 409


def test_recovery_code_works_once(local):
    old = local.post("/api/desktop/setup", json=SETUP).json()["recovery_code"]
    local.cookies.clear()
    body = {"email": "me@x.sa", "code": old.lower().replace("-", " "), "new": "another good password"}
    assert local.post("/api/desktop/recover", json=body | {"code": "WRONG"}).status_code == 401
    r = local.post("/api/desktop/recover", json=body)
    assert r.status_code == 200 and r.json()["recovery_code"] != old
    assert local.post("/api/desktop/recover", json=body).status_code == 401
    login = {"email": "me@x.sa", "password": "another good password"}
    assert local.post("/api/auth/login", json=login).status_code == 200
    assert local.post("/api/desktop/recovery-code", json={"current": "wrong"}).status_code == 422
    fresh = local.post("/api/desktop/recovery-code", json={"current": login["password"]}).json()["recovery_code"]
    assert local.post("/api/desktop/recover", json=body | {"code": r.json()["recovery_code"]}).status_code == 401
    assert local.post("/api/desktop/recover", json=body | {"code": fresh}).status_code == 200


def fill(http) -> str:
    """One company with a chart, a posted trial balance, customer balances and an answer. Everything is fictional."""
    [company] = http.get("/api/auth/me").json()["companies"]
    path = f"/companies/{company['id']}"

    def call(method, url, expect=200, **kw):
        r = http.request(method, f"/api{url}", **kw)
        assert r.status_code == expect, (url, r.status_code, r.text[:500])
        return r.json()

    w = type("One", (), {"acc": staticmethod(call), "mgr": staticmethod(call), "path": path})
    december = year(w)[-1]
    post_chart(w)
    partner = map_file(call, path, upload(call, path, ledger([("مؤسسة أ", 10)], 10), "customer_balances"), period_id=december["id"])
    for batch in (ready(w, december), partner):
        call("POST", f"{path}/imports/{batch['id']}/submit")
        call("POST", f"{path}/imports/{batch['id']}/approve", json={})
    confirm_lines(w, **CHOICES)
    answer = {"kind": "lease_due", "as_of": "2025-12-31", "amount": "5"}
    call("PUT", f"{path}/statement-answers", json={"answers": [answer], "reason": "made-up"})
    call("PUT", f"{path}/partner-balances/placement", json={"kind": "customer_balances", "names": ["مؤسسة أ"], "line": "customer_advances"})
    call("PUT", f"{path}/brand/colours", json={"primary": "#1f4e9c"})
    call("PUT", f"{path}/dashboard-layout", json={"cards": ["trend"]})
    call("PUT", f"{path}/zakat", json={"end": "2025-12-31", "no_adjustments": True, "adjustments": []})
    call("POST", f"{path}/statements/approval", 201, json={"start": "2025-01-01", "end": "2025-12-31", "accept_points": True})
    return company["id"]


def rows(company: str | None = None) -> dict[str, int]:
    with get_engine().connect() as c:
        tables = [t for t in Base.metadata.sorted_tables if company is None or "company_id" in t.c]
        where = lambda t: "" if company is None else f" WHERE company_id = '{company}'"
        return {t.name: c.execute(text(f"SELECT count(*) FROM {t.name}{where(t)}")).scalar() for t in tables}


def test_reset_one_company(local):
    local.post("/api/desktop/setup", json=SETUP)
    first = fill(local)
    backups = []
    local.app.state.host = SimpleNamespace(backup=lambda reason: backups.append(rows()) or f"{reason}.dump")
    # A second company must not lose anything
    other = local.post("/api/admin/companies", json={"code": "2", "name_ar": "ب", "name_en": "B", "require_separate_approver": False}).json()["id"]
    me = local.get("/api/auth/me").json()["id"]
    local.put(f"/api/admin/users/{me}/companies/{other}", json={"role": "financial_manager"})
    local.put(f"/api/admin/users/{me}/companies/{first}", json={"role": None})
    assert fill(local) == other
    local.put(f"/api/admin/users/{me}/companies/{first}", json={"role": "financial_manager"})
    before = rows(other)
    assert all(before.values()), before  # nothing in this test is empty, so nothing is missed below

    body = {"password": PASSWORD, "company_id": first}
    assert local.post("/api/desktop/reset", json=body | {"password": "wrong"}).status_code == 422
    assert local.post("/api/desktop/reset", json=body | {"company_id": str(uuid.uuid4())}).status_code == 404 and not backups
    assert local.post("/api/desktop/reset", json=body).json() == {"backup": "reset.dump"} and len(backups) == 1
    left = rows(first)
    assert {t for t, n in left.items() if n} == {"memberships", "company_brands", "audit_log"} and rows(other) == before
    assert local.get(f"/api/companies/{first}/audit-log").json()[0]["action"] == "company.reset"
    with pytest.raises(DBAPIError, match="append-only"), get_engine().begin() as c:
        c.execute(text("DELETE FROM trial_balance_lines"))
    with pytest.raises(DBAPIError, match="frozen"), get_engine().begin() as c:
        c.execute(text("DELETE FROM import_rows"))
    # The emptied company works again from the start
    local.put(f"/api/admin/users/{me}/companies/{other}", json={"role": None})
    assert fill(local) == first


def test_reset_everything(local):
    local.post("/api/desktop/setup", json=SETUP)
    fill(local)

    def broken(reason):
        raise OSError("disk full")

    local.app.state.host = SimpleNamespace(backup=broken)
    before = rows()
    assert local.post("/api/desktop/reset", json={"password": PASSWORD}).status_code == 503 and rows() == before
    local.app.state.host = SimpleNamespace(backup=lambda reason: "copy.dump")
    local.post("/api/admin/users", json={"email": "b@x.sa", "full_name": "B", "password": PASSWORD})
    assert local.post("/api/desktop/reset", json={"password": PASSWORD}).status_code == 200
    assert not any(rows().values())
    assert local.get("/api/auth/me").status_code == 401 and local.get("/api/desktop/status").json() == {"needs_setup": True}
    assert local.post("/api/desktop/setup", json=SETUP).status_code == 201
    fill(local)


def test_wrong_codes_lock_the_account(local):
    code = local.post("/api/desktop/setup", json=SETUP).json()["recovery_code"]
    for _ in range(5):
        local.post("/api/desktop/recover", json={"email": "me@x.sa", "code": "WRONG", "new": PASSWORD})
    assert local.post("/api/desktop/recover", json={"email": "me@x.sa", "code": code, "new": PASSWORD}).status_code == 401


def test_only_this_computer_and_only_the_interface(local):
    assert local.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    assert local.get("/imports/5").text == "<p>home</p>"
    assert "frame-ancestors 'none'" in local.get("/").headers["content-security-policy"]
    assert local.get("/assets/a.js").headers["content-type"].startswith("text/javascript")
    assert "secret" not in local.get("/..%2fsecret.txt").text
    assert local.get("/api/nothing").status_code == 404


def test_quit_needs_someone_signed_in(local):
    asked = []
    local.app.state.host = SimpleNamespace(quit=lambda: asked.append(1))
    assert local.post("/api/desktop/quit").status_code == 401 and not asked
    local.post("/api/desktop/setup", json=SETUP)
    assert local.post("/api/desktop/quit").status_code == 204 and asked
    assert local.get("/api/health").json()["pdf"] is False  # this computer cannot make them, so the browser prints


def test_hosted_server_has_none_of_it(world):
    assert not any(getattr(r, "path", "").startswith(desktop.router.prefix) for r in main.app.routes)
    world.admin("GET", "/desktop/status", 404)
