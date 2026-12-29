"""Saving a copy of the books and bringing one back, with PostgreSQL's own tools as the installed program uses them."""

import os
import shutil
import subprocess
from pathlib import Path

import psycopg
import pytest
from sqlalchemy import make_url, text

from alembic import command
from app import backup
from app.db import get_engine

from .conftest import BACKEND, PASSWORD, URL
from .test_desktop import SETUP, fill, local, rows  # noqa: F401

LOGIN = {"email": "me@x.sa", "password": PASSWORD}


def tool(name: str, *args, password: str | None = None) -> int:
    path = shutil.which(name) or f"/usr/lib/postgresql/16/bin/{name}"
    env = os.environ | {"PGPASSWORD": password or make_url(URL).password or ""}
    return subprocess.run([path, *map(str, args)], check=False, env=env, capture_output=True).returncode


def dump(target: Path, database: str | None = None) -> Path:
    u = make_url(URL)
    where = ("-h", u.host, "-p", u.port or 5432, "-U", u.username)
    assert tool("pg_dump", *where, "-Fc", "-f", target, database or u.database) == 0
    return target


class Host:
    """What launcher.py provides, on any system."""

    migrations = str(BACKEND / "alembic")

    def __init__(self, folder: Path):
        self.backups, self.reasons, self.pages, self.full = folder, [], {}, False

    def backup(self, reason: str) -> str:
        self.reasons.append(reason)
        return str(dump(self.backups / f"before-{reason}-{len(self.reasons)}.dump"))

    def fresh_copy(self) -> Path:
        if self.full:
            raise OSError("disk full")
        return dump(self.backups / "saving-1.tmp")

    def pg_restore(self, *args, password: str) -> int:
        return tool("pg_restore", *args, password=password)

    def pdf(self, page: str) -> bytes:
        return b"%PDF" + page.encode()


@pytest.fixture
def pc(local, tmp_path):  # noqa: F811
    folder = tmp_path / "backups"
    folder.mkdir()
    local.app.state.host = local.host = Host(folder)
    local.post("/api/desktop/setup", json=SETUP)
    return local


def leftovers() -> list[str]:
    with get_engine().connect() as c:
        found = c.execute(text("SELECT datname FROM pg_database WHERE datname ~ '_(incoming|next|old)$' UNION ALL SELECT rolname FROM pg_roles WHERE rolname = :r"), {"r": backup.READER})
        return [x for (x,) in found]


def test_save_change_and_bring_back(pc, tmp_path):
    company = fill(pc)
    pc.host.full = True
    assert pc.post("/api/desktop/backups/save").status_code == 503
    pc.host.full = False
    r = pc.post("/api/desktop/backups/save")
    assert r.status_code == 200 and "FinPlatform-backup-" in r.headers["content-disposition"]
    assert not list(pc.host.backups.iterdir())  # the program keeps no second copy of a download
    mine = tmp_path / "نسختي.dump"
    mine.write_bytes(r.content)
    saved = rows()
    report = pc.get(f"/api/companies/{company}/statements/periods").json()

    pc.post("/api/admin/companies", json={"code": "2", "name_ar": "ب", "name_en": "B"})
    pc.put(f"/api/companies/{company}/brand/colours", json={"primary": "#aa0000"})
    changed = rows()
    with open(mine, "rb") as f:
        assert pc.post("/api/desktop/restore", data={"password": "wrong"}, files={"file": f}).status_code == 422
        assert rows()["companies"] == 2 and pc.host.reasons == []
        f.seek(0)
        r = pc.post("/api/desktop/restore", data={"password": PASSWORD}, files={"file": f})
    assert r.status_code == 200, r.text
    assert r.json()["emails"] == ["me@x.sa"] and pc.host.reasons == ["restore"]
    assert leftovers() == [] and not list(pc.host.backups.glob("*.partial"))
    now = rows()
    # The record of the saving came after the copy; the record of the restore takes its place
    assert now.pop("login_sessions") == 0 and now.pop("audit_log") == saved.pop("audit_log")
    saved.pop("login_sessions")
    assert now == saved

    assert pc.get("/api/auth/me").status_code == 401  # restored books are opened with their own password
    assert pc.post("/api/auth/login", json=LOGIN).status_code == 200
    assert pc.get(f"/api/companies/{company}/statements/periods").json() == report
    assert pc.get(f"/api/companies/{company}/brand").json()["primary"] == "#1f4e9c"
    # Posted figures are protected again, and new entries number on from the old ones
    with pytest.raises(Exception, match="append-only|frozen|not allowed|cannot"), get_engine().begin() as c:
        c.execute(text("DELETE FROM audit_log"))
    assert pc.put(f"/api/companies/{company}/brand/colours", json={"primary": "#00aa00"}).status_code == 200

    # The copy made before it brings the replaced books back, from the program's own list
    [kept] = pc.get("/api/desktop/backups").json()
    assert kept["kind"] == "before_restore" and kept["size"] > 1000
    assert pc.post("/api/desktop/restore", data={"password": PASSWORD, "name": "../x.dump"}).status_code == 404
    assert pc.post("/api/desktop/restore", data={"password": PASSWORD, "name": kept["name"]}).status_code == 200
    assert rows()["companies"] == changed["companies"] == 2


def test_new_computer(pc, tmp_path):
    company = fill(pc)
    copy = pc.post("/api/desktop/backups/save").content
    pc.post("/api/desktop/reset", json={"password": PASSWORD})
    pc.host.reasons.clear()
    assert [x["kind"] for x in pc.get("/api/desktop/backups").json()] == ["before_reset"]
    r = pc.post("/api/desktop/restore", files={"file": copy})
    assert r.status_code == 200 and r.json()["backup"] is None and pc.host.reasons == []
    assert pc.get("/api/desktop/backups").status_code == 401  # there are books to protect again
    assert pc.post("/api/desktop/restore", files={"file": copy}).status_code == 401
    assert pc.post("/api/auth/login", json=LOGIN).json()["companies"][0]["id"] == company


def refused(pc, content: bytes, code: str, status: int = 422) -> None:
    before = rows()
    r = pc.post("/api/desktop/restore", data={"password": PASSWORD}, files={"file": content})
    assert (r.status_code, r.json()["detail"]["code"]) == (status, code)
    assert rows() == before and leftovers() == [] and pc.get("/api/auth/me").status_code == 200


def test_unusable_files_change_nothing(pc, tmp_path):
    whole = dump(tmp_path / "a.dump").read_bytes()
    refused(pc, b"not a backup", "backup_invalid")
    refused(pc, whole[: len(whole) // 2], "backup_invalid")
    with get_engine().begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = '9999'"))
    refused(pc, dump(tmp_path / "b.dump").read_bytes(), "backup_newer")
    with get_engine().begin() as c:
        c.execute(text("UPDATE alembic_version SET version_num = '0006'"))

    def broken(reason):
        raise OSError("disk full")

    pc.host.backup = broken
    refused(pc, whole, "backup_failed_restore", 503)


def test_a_file_cannot_carry_commands(pc, tmp_path):
    """Code hidden in a backup never runs as the owner of the books, and never becomes part of them."""
    with get_engine().begin() as c:
        c.execute(text("CREATE FUNCTION planted() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RETURN NEW; END $$"))
        c.execute(text("CREATE TRIGGER planted BEFORE INSERT ON companies FOR EACH ROW EXECUTE FUNCTION planted()"))
    content = dump(tmp_path / "a.dump").read_bytes()
    assert pc.post("/api/desktop/restore", data={"password": PASSWORD}, files={"file": content}).status_code == 200
    with get_engine().connect() as c:
        assert c.execute(text("SELECT count(*) FROM pg_proc WHERE proname = 'planted'")).scalar() == 0

    # A command that only the owner may run stops the file
    pc.post("/api/auth/login", json=LOGIN)
    mark = tmp_path / "ran"
    mark.parent.chmod(0o777)
    with get_engine().begin() as c:
        c.execute(text(f"""CREATE FUNCTION run_it() RETURNS int LANGUAGE plpgsql IMMUTABLE AS $$ BEGIN
            IF current_user = '{backup.READER}' THEN COPY (SELECT 1) TO PROGRAM 'cat > {mark}'; END IF; RETURN 1; END $$"""))
        c.execute(text("CREATE TABLE bait (a int)"))
        c.execute(text("INSERT INTO bait VALUES (1)"))
        c.execute(text("CREATE INDEX bait_run ON bait ((run_it()))"))
    refused(pc, dump(tmp_path / "b.dump").read_bytes(), "backup_invalid")
    assert not mark.exists()


def test_backup_of_an_earlier_version(pc, tmp_path):
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", pc.host.migrations)
    command.downgrade(cfg, "0002")
    old = dump(tmp_path / "old.dump").read_bytes()
    command.upgrade(cfg, "head")
    r = pc.post("/api/desktop/restore", data={"password": PASSWORD}, files={"file": old})
    assert r.status_code == 200, r.text
    with get_engine().connect() as c:
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0008"
    assert pc.post("/api/auth/login", json=LOGIN).status_code == 200


def test_the_reader_role_owns_nothing_here(pc):
    with psycopg.connect(make_url(URL).set(drivername="postgresql").render_as_string(hide_password=False)) as c:
        assert c.execute("SELECT count(*) FROM pg_roles WHERE rolname = %s", [backup.READER]).fetchone() == (0,)


def test_report_page_is_printed_once(pc):
    company = fill(pc)
    body = {"report": "statements", "format": "pdf", "start": "2025-01-01", "end": "2025-12-31", "page": "<p>قائمة</p>"}
    r = pc.post(f"/api/companies/{company}/reports", json=body)
    assert r.content == b"%PDF" + "<p>قائمة</p>".encode() and r.headers["content-type"] == "application/pdf"
    assert pc.post(f"/api/companies/{company}/reports", json=body | {"format": "html", "page": None}).status_code == 204
    pc.host.pages["abc"] = body["page"]
    r = pc.get("/api/desktop/print/abc")
    assert r.text == body["page"] and "default-src 'none'" in r.headers["content-security-policy"]
    assert pc.get("/api/desktop/print/abc").status_code == 404
