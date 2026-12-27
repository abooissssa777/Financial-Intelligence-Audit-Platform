"""The installed Windows program: a private PostgreSQL, the API and the interface, in one window.

Everything listens on 127.0.0.1 only. Books live in C:\\ProgramData\\FinPlatform\\<account id>, readable only by the
Windows account that created them. That path is always plain ASCII, which PostgreSQL needs and a user profile under an
Arabic name does not give."""

import base64
import ctypes
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

TITLE = "منصة الذكاء المالي والتدقيق"
MUTEX = "FinPlatformDesktop"  # installer.iss waits on the same name
WEB_PORT = 47613  # fixed so the language and company choices stored by the window survive a restart
KEEP_BACKUPS = 14
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
PG = Path(sys.executable).parent / "pgsql" / "bin"
log = logging.getLogger("desktop")

SPLASH = """<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8"><style>
body{font:16px/1.7 "Segoe UI",Tahoma,sans-serif;background:#f6f5f1;color:#1d2a26;display:grid;place-items:center;
height:100vh;margin:0;text-align:center}main{max-width:34rem;padding:2rem}h1{font-size:1.4rem;color:#0f5c4a}
p{margin:.3rem 0}[dir=ltr]{color:#5c6a65}code{font-size:.8rem;word-break:break-all}</style><main>%s</main></html>"""
STARTING = SPLASH % (
    f"<h1>{TITLE}</h1><p>جارٍ فتح البرنامج… أول مرة قد تستغرق دقيقة.</p>"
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
            creationflags=subprocess.CREATE_NO_WINDOW, **kw,
        )  # fmt: skip


def account_sid() -> str:
    out = subprocess.run(
        [Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", "/user", "/fo", "csv", "/nh"],
        capture_output=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout  # fmt: skip
    return re.search(rb"S-1-[\d-]+", out)[0].decode()  # bytes: the account name may be in any code page


def private_folder() -> Path:
    sid = account_sid()
    folder = Path(os.environ["ProgramData"]) / "FinPlatform" / sid
    folder.mkdir(parents=True, exist_ok=True)
    # Only this account, SYSTEM and Administrators. The account is named itself because PostgreSQL drops
    # administrator rights before it opens its files.
    subprocess.run(
        [Path(os.environ["SystemRoot"]) / "System32" / "icacls.exe", folder, "/inheritance:r", "/grant:r",
         f"*{sid}:(OI)(CI)F", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"],
        capture_output=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )  # fmt: skip
    return folder


def free_port(preferred: int = 0) -> int:
    for port in (preferred, 0):
        with socket.socket() as s:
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
        env = os.environ | {"PGPASSWORD": password or self.secret.read_text(), "PGCLIENTENCODING": "UTF8"}
        return run(PG / f"{name}.exe", *args, out=self.log, env=env, **kw).returncode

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
            "-o", f"-p {self.port} -c listen_addresses=127.0.0.1",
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
        partial = target.with_suffix(".partial")
        self.need(
            "pg_dump", "-h", "127.0.0.1", "-p", self.port, "-U", "fin", "-Fc", "-f", partial, "fin", timeout=900
        )
        partial.replace(target)


class Host:
    """What the interface asks of Windows, handed to the API as `app.state.host` (see app/routers/desktop.py)."""

    def __init__(self, db: Database, window):
        self.db, self.window = db, window
        self.backups, self.backup, self.migrations = db.backups, db.backup_before, str(BUNDLE / "alembic")
        self.pages: dict[str, str] = {}  # finished reports waiting for the hidden window to open them, each once
        self.address = ""
        self.printing = threading.Lock()

    def pg_restore(self, *args: object, password: str) -> int:
        return self.db.tool("pg_restore", *args, password=password, timeout=900)

    @staticmethod
    def on_screen(window, action):
        """Run `action(form)` on the thread that owns the windows, which Windows Forms requires, and return its result."""
        from System import Func, Type

        out = {}

        def go():
            try:
                out["result"] = action(window.native)
            except Exception as e:
                out["error"] = e

        window.native.Invoke(Func[Type](go))
        if "error" in out:
            raise out["error"]
        return out["result"]

    def save_copy(self) -> str | None:
        """Ask where, then put a fresh copy there. None when the person closed the window without choosing."""

        def ask(form):
            import System.Windows.Forms as WinForms

            d = WinForms.SaveFileDialog()
            d.Title = "حفظ نسخة احتياطية - Save a backup"
            d.Filter = "نسخة احتياطية - Backup (*.dump)|*.dump"
            d.DefaultExt, d.AddExtension, d.RestoreDirectory = "dump", True, True
            d.FileName = f"FinPlatform-backup-{datetime.now():%Y-%m-%d-%H%M}.dump"
            return d.FileName if d.ShowDialog(form) == WinForms.DialogResult.OK else None

        if not (chosen := self.on_screen(self.window, ask)):
            return None
        # PostgreSQL's tools cannot write to a path with Arabic in it, so the copy is made here and then moved there
        self.backups.mkdir(exist_ok=True)
        made = self.backups / "saving.tmp"
        try:
            self.db.copy(made)
            shutil.copyfile(made, chosen)
        finally:
            made.unlink(missing_ok=True)
        return chosen

    def pdf(self, page: str) -> bytes:
        """Print a finished page to PDF in a hidden window: the same engine that shows it, so Arabic and charts match."""
        import webview

        with self.printing:
            token = secrets.token_urlsafe(24)
            self.pages[token] = page
            window = webview.create_window("PDF", url=f"{self.address}api/desktop/print/{token}", hidden=True)
            try:
                end = time.monotonic() + 60
                while not self.shown(window):
                    if time.monotonic() > end:
                        raise TimeoutError("the page did not open")
                    time.sleep(0.1)
                log.info("report page ready")
                made = self.devtools(window, "Page.printToPDF", {"printBackground": True, "preferCSSPageSize": True})
                log.info("report printed")
                return base64.b64decode(made["data"])
            finally:
                self.pages.pop(token, None)
                window.destroy()

    def shown(self, window) -> bool:
        """Whether the report and its fonts have loaded. A question asked while the window moves from its blank page to the
        report is refused or never answered, so it does not wait for anything in the page and is simply asked again."""
        question = (
            "document.body && document.body.offsetHeight,"  # laying the page out is what starts its fonts loading
            "[document.readyState, document.fonts.status, location.pathname].join(' ')"
        )
        try:
            answer = self.devtools(window, "Runtime.evaluate", {"expression": question}, 5)
        except Exception as e:
            log.info("report page not ready: %s", type(e).__name__)
            return False
        return bool(answer) and answer["result"].get("value", "").startswith("complete loaded /api/desktop/print/")

    def devtools(self, window, method: str, params: dict, timeout: float = 120) -> dict | None:
        """One DevTools command to a window. None while it is still starting."""

        def start(form):
            core = form.browser.webview.CoreWebView2
            return core and core.CallDevToolsProtocolMethodAsync(method, json.dumps(params))

        if not (window.native and (task := self.on_screen(window, start))):
            return None
        end = time.monotonic() + timeout
        while not task.IsCompleted:
            if time.monotonic() > end:
                raise TimeoutError(method)
            time.sleep(0.05)
        return json.loads(task.Result)


class Program:
    def __init__(self, folder: Path):
        self.folder, self.db, self.server = folder, Database(folder), None
        self.closing = threading.Event()
        self.lock = threading.Lock()
        self.running = False

    def open(self, window) -> None:
        try:
            with self.lock:
                if self.closing.is_set():
                    return
                self.running = True
                self.db.start()
                url = self.serve(window)
            if not self.closing.is_set():
                window.load_url(url)
        except Exception:
            log.exception("start failed")
            if not self.closing.is_set():
                window.load_html(FAILED.replace("{log}", str(self.folder / "logs")))

    def serve(self, window) -> str:
        os.environ |= {
            "FIN_DATABASE_URL": self.db.url(),
            "FIN_DESKTOP": "true",
            "FIN_COOKIE_SECURE": "false",  # plain http, but it never leaves this computer
            "FIN_STATIC_DIR": str(BUNDLE / "web"),
        }
        import uvicorn
        from alembic import command
        from alembic.config import Config
        from sqlalchemy import inspect

        from app.db import get_engine

        if inspect(get_engine()).has_table("users"):
            self.db.backup()
        cfg = Config()
        cfg.set_main_option("script_location", str(BUNDLE / "alembic"))
        command.upgrade(cfg, "head")

        from app.main import app

        port = free_port(WEB_PORT)
        host = app.state.host = Host(self.db, window)
        host.address = f"http://127.0.0.1:{port}/"
        self.server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False, server_header=False)
        )
        threading.Thread(target=self.server.run, daemon=True).start()
        for _ in range(300):
            if self.server.started:
                return host.address
            time.sleep(0.1)
        raise RuntimeError("the server did not start")

    def close(self) -> None:
        self.closing.set()
        with self.lock:  # a window closed during start-up waits for it, then stops what it started
            if self.server:
                self.server.should_exit = True
            if self.running:
                self.db.stop()


def show_running_window() -> None:
    user32 = ctypes.windll.user32
    if handle := user32.FindWindowW(None, TITLE):
        user32.ShowWindow(handle, 9)  # restore
        user32.SetForegroundWindow(handle)


def main() -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, MUTEX)
    if ctypes.get_last_error() == 183:  # already open
        show_running_window()
        return
    folder = private_folder()
    (folder / "logs").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[RotatingFileHandler(folder / "logs" / "program.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")],
    )  # fmt: skip
    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["ALLOW_FILE_URLS"] = False
    if port := os.environ.get("FIN_TEST_WINDOW_PORT"):  # try_installed.py drives the window through this
        webview.settings["REMOTE_DEBUGGING_PORT"] = int(port)
    program = Program(folder)
    window = webview.create_window(TITLE, html=STARTING, width=1280, height=820, min_size=(420, 560), maximized=True)
    try:
        webview.start(
            program.open, (window,), gui="edgechromium", private_mode=False, storage_path=str(folder / "window")
        )
    finally:
        program.close()
        log.info("closed")


if __name__ == "__main__":
    main()
