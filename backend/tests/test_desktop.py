"""The routes and guards that exist only in the installed program."""

import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import get_settings
from app.routers import desktop

from .conftest import PASSWORD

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


def test_hosted_server_has_none_of_it(world):
    assert not any(getattr(r, "path", "").startswith(desktop.router.prefix) for r in main.app.routes)
    world.admin("GET", "/desktop/status", 404)
