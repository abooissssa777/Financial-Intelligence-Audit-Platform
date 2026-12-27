"""The installed program: a private PostgreSQL, the API and the interface, opened in the computer's own browser.

Everything listens on 127.0.0.1 only. windows.py and mac.py hold what differs between the two systems. Books live in
C:\\ProgramData\\FinPlatform\\<account id> on Windows, a path that is always plain ASCII, which PostgreSQL needs there and a
user profile under an Arabic name does not give; on a Mac in ~/Library/Application Support/FinPlatform."""

import logging
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from functools import partial
from logging.handlers import RotatingFileHandler
from pathlib import Path

if sys.platform == "win32":
    import windows as system
else:
    import mac as system

TITLE = "منصة الذكاء المالي والتدقيق"
WEB_PORT = 47613  # fixed so the address can be bookmarked and the browser keeps the sign-in and the language
ADDRESS = "address.txt"  # where the running program answers
KEEP_BACKUPS = 14
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
EXE = ".exe" if sys.platform == "win32" else ""
log = logging.getLogger("desktop")

SPLASH = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><title>FinPlatform</title><style>
body{font:16px/1.7 "Segoe UI",Tahoma,sans-serif;background:#f6f5f1;color:#1d2a26;display:grid;place-items:center;
height:100vh;margin:0;text-align:center}main{max-width:34rem;padding:2rem}h1{font-size:1.4rem;color:#0f5c4a}
p{margin:.3rem 0}[dir=ltr]{color:#5c6a65}code{font-size:.8rem;word-break:break-all}</style><main>%s</main></html>"""
STARTING = SPLASH.replace("<style>", '<meta http-equiv="refresh" content="1"><style>') % (
    f"<h1>{TITLE}</h1>"
    "<p>جارٍ فتح البرنامج… أول مرة قد تستغرق دقيقة.</p>"
    '<p dir="ltr">Opening… the first time can take a minute.</p>'
)
FAILED = SPLASH % (
    "<h1>تعذر فتح البرنامج</h1><p>بياناتك لم تتغير. أعد تشغيل الجهاز ثم افتح البرنامج مرة أخرى. "
    "إن تكرر ذلك فأرسل هذا الملف لمن أعطاك البرنامج:</p>"
    '<p dir="ltr">The program could not open. Your data is unchanged. Restart the computer and try again. '
    'If it repeats, send this file to whoever gave you the program:</p><p dir="ltr"><code>{log}</code></p>'
)


def run(*args: object, timeout: int = 180, **kw) -> subprocess.CompletedProcess:
    """Run a PostgreSQL tool without a console window. Output goes to the log only when it fails."""
    log.info("run %s", Path(str(args[0])).name)
    # A server started by pg_ctl inherits pipes and would keep them open for ever, so output goes to a file
    out = kw.pop("out")
    with open(out, "ab") as f:
        return subprocess.run(
            [str(a) for a in args], stdin=subprocess.DEVNULL, stdout=f, stderr=f, timeout=timeout,
            **system.HIDDEN, **kw,
        )  # fmt: skip


def free_port(preferred: int = 0) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
            if sys.platform != "win32":  # there the port of a program closed a moment ago counts as taken without this
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise OSError("no free port")


class Database:
    def __init__(self, folder: Path):
        self.folder, self.data = folder, folder / "database"
        self.log = folder / "logs" / "database.log"
        self.secret = folder / "database.key"
        self.backups = folder / "backups"
        self.port = 0

    def url(self) -> str:
        return f"postgresql+psycopg://fin:{self.secret.read_text()}@127.0.0.1:{self.port}/fin"

    def tool(self, name: str, *args: object, password: str | None = None, **kw) -> int:
        env = os.environ | {"PGPASSWORD": password or self.secret.read_text(), "PGCLIENTENCODING": "UTF8", "LC_ALL": "C"}
        return run(system.PG / f"{name}{EXE}", *args, out=self.log, env=env, **kw).returncode

    def need(self, name: str, *args: object, **kw) -> None:
        if code := self.tool(name, *args, **kw):
            raise RuntimeError(f"{name} failed with {code}; see {self.log}")

    def create(self) -> None:
        """Built beside its final place and renamed last, so an interrupted first run starts again cleanly."""
        building = self.folder / "database.new"
        shutil.rmtree(building, ignore_errors=True)
        self.secret.write_text(secrets.token_hex(24))
        self.need(
            "initdb", "-D", building, "-U", "fin", "-E", "UTF8", "--locale=C", "-A", "scram-sha-256",
            f"--pwfile={self.secret}",
        )  # fmt: skip
        building.rename(self.data)

    def start(self) -> None:
        if not self.data.exists():
            self.create()
        elif self.tool("pg_ctl", "status", "-D", self.data) == 0:  # left running by a crash
            self.stop()
        self.port = free_port()
        self.need(
            "pg_ctl", "start", "-w", "-t", 120, "-D", self.data, "-l", self.folder / "logs" / "postgres.log",
            "-o", f"-p {self.port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=",
        )  # fmt: skip
        import psycopg

        with psycopg.connect(
            host="127.0.0.1", port=self.port, user="fin", password=self.secret.read_text(), dbname="postgres",
            autocommit=True,
        ) as c:  # fmt: skip
            if not c.execute("SELECT 1 FROM pg_database WHERE datname = 'fin'").fetchone():
                c.execute("CREATE DATABASE fin")

    def stop(self) -> None:
        if self.tool("pg_ctl", "stop", "-w", "-t", 60, "-m", "fast", "-D", self.data):
            log.error("the database did not stop cleanly")

    def backup(self) -> None:
        """One copy a day, taken before anything changes the database. The newest KEEP_BACKUPS stay."""
        self.backups.mkdir(exist_ok=True)
        target = self.backups / f"{datetime.now():%Y-%m-%d}.dump"
        if target.exists():
            return
        self.copy(target)
        for old in sorted(self.backups.glob("[0-9]*.dump"))[:-KEEP_BACKUPS]:
            old.unlink()

    def backup_before(self, reason: str) -> str:
        """A copy before a "reset" or a "restore", which the daily clean-up never removes. Returns where it is."""
        self.backups.mkdir(exist_ok=True)
        target = self.backups / f"before-{reason}-{datetime.now():%Y-%m-%d-%H%M%S}.dump"
        self.copy(target)
        return str(target)

    def copy(self, target: Path) -> None:
        unfinished = target.with_suffix(".partial")
        self.need(
            "pg_dump", "-h", "127.0.0.1", "-p", self.port, "-U", "fin", "-Fc", "-f", unfinished, "fin", timeout=900
        )
        unfinished.replace(target)


class Host:
    """What the interface asks of the computer, handed to the API as `app.state.host` (see app/routers/desktop.py)."""

    def __init__(self, program: "Program"):
        db = self.db = program.db
        self.backups, self.backup, self.migrations = db.backups, db.backup_before, str(BUNDLE / "alembic")
        self.pages: dict[str, str] = {}  # finished reports waiting to be printed, each opened once
        self.address, self.quit = program.address, program.quitting.set
        # Without a way to make PDF files here, the interface opens the browser's print window
        self.pdf = None if sys.platform == "darwin" and not system.browser() else partial(system.Pdf().pdf, self)

    def pg_restore(self, *args: object, password: str) -> int:
        return self.db.tool("pg_restore", *args, password=password, timeout=900)

    def fresh_copy(self) -> Path:
        """A copy for the browser to download. Whoever asked for it deletes it."""
        self.backups.mkdir(exist_ok=True)
        made = self.backups / f"saving-{secrets.token_hex(8)}.tmp"
        self.db.copy(made)
        return made


class Gate:
    """Answers the browser from the first moment: a waiting page that asks again, then the program itself."""

    def __init__(self):
        self.app, self.page = None, STARTING

    async def __call__(self, scope, receive, send):
        if self.app:
            return await self.app(scope, receive, send)
        if scope["type"] == "http":
            headers = [(b"content-type", b"text/html; charset=utf-8"), (b"cache-control", b"no-store")]
            await send({"type": "http.response.start", "status": 503, "headers": headers})
            await send({"type": "http.response.body", "body": self.page.encode()})


class Program:
    def __init__(self, folder: Path):
        self.folder, self.db, self.server, self.gate = folder, Database(folder), None, Gate()
        self.address = ""
        self.quitting = threading.Event()  # set by anything that wants the program to end
        self.lock = threading.Lock()
        self.running = self.closed = False

    def show(self) -> None:
        if self.address:
            system.open_browser(self.address)

    def open(self) -> None:
        try:
            with self.lock:
                if self.closed:
                    return
                self.listen()
                self.show()
                self.running = True
                self.db.start()
                self.gate.app = self.build()
            log.info("ready")
        except Exception:
            log.exception("start failed")
            self.gate.page = FAILED.replace("{log}", str(self.folder / "logs"))
            time.sleep(30)  # long enough for the browser to show it; opening the program again then starts afresh
            self.quitting.set()

    def listen(self) -> None:
        import uvicorn

        port = free_port(WEB_PORT)
        self.server = uvicorn.Server(
            uvicorn.Config(self.gate, host="127.0.0.1", port=port, log_config=None, access_log=False, server_header=False,
                           lifespan="off", proxy_headers=False, timeout_graceful_shutdown=5)
        )  # fmt: skip
        threading.Thread(target=self.server.run, daemon=True).start()
        for _ in range(300):
            if self.server.started:
                self.address = f"http://127.0.0.1:{port}/"
                (self.folder / ADDRESS).write_text(self.address)
                return
            time.sleep(0.1)
        raise RuntimeError("the server did not start")

    def build(self):
        os.environ |= {
            "FIN_DATABASE_URL": self.db.url(),
            "FIN_DESKTOP": "true",
            "FIN_COOKIE_SECURE": "false",  # plain http, but it never leaves this computer
            "FIN_STATIC_DIR": str(BUNDLE / "web"),
        }
        from alembic import command
        from alembic.config import Config
        from sqlalchemy import inspect

        from app.db import get_engine

        for left in self.db.backups.glob("saving-*"):  # downloads a crash cut short
            left.unlink()
        if inspect(get_engine()).has_table("users"):
            self.db.backup()
        cfg = Config()
        cfg.set_main_option("script_location", str(BUNDLE / "alembic"))
        command.upgrade(cfg, "head")

        from app.main import app

        app.state.host = Host(self)
        return app

    def close(self) -> None:
        with self.lock:  # asked to end during start-up, it waits for that and then stops what was started
            if self.closed:
                return
            self.closed = True
            (self.folder / ADDRESS).unlink(missing_ok=True)
            if self.server:
                self.server.should_exit = True
            if self.running:
                self.db.stop()
        log.info("closed")


def show_running(folder: Path) -> None:
    """The program is already open, so its icon only brings its page up. It may still be starting."""
    for _ in range(100):
        if (note := folder / ADDRESS).exists() and (address := note.read_text()):
            return system.open_browser(address)
        time.sleep(0.1)


def main() -> None:
    folder = system.private_folder()
    if not system.claim(folder):
        return show_running(folder)
    (folder / ADDRESS).unlink(missing_ok=True)  # left by a crash
    (folder / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[RotatingFileHandler(folder / "logs" / "program.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")],
    )  # fmt: skip
    program = Program(folder)
    try:
        system.loop(program)
    finally:
        program.close()


if __name__ == "__main__":
    main()
