"""What the program asks of Windows: its private folder, one copy at a time, and PDF files made by WebView2."""

import base64
import ctypes
import json
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

NAME = "FinPlatformDesktop"  # installer.iss looks for the same name
QUIT = NAME + "Quit"  # and sets this event, so an update can close a program that has no window
PG = Path(sys.executable).parent / "pgsql" / "bin"
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW}
log = logging.getLogger("desktop")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateEventW.restype = ctypes.c_void_p
kernel32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_ulong)


def account_sid() -> str:
    out = subprocess.run(
        [Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", "/user", "/fo", "csv", "/nh"],
        capture_output=True, check=True, **HIDDEN,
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
        capture_output=True, check=True, **HIDDEN,
    )  # fmt: skip
    return folder


def claim(folder: Path) -> bool:
    """Whether this is the only copy running for this account. Windows forgets the name when the program ends."""
    kernel32.CreateMutexW(None, False, NAME)
    return ctypes.get_last_error() != 183


def open_browser(address: str) -> None:
    os.startfile(address)


class Pdf:
    """Prints a finished page in a window nobody sees."""

    def __init__(self):
        self.printing = threading.Lock()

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

    def pdf(self, host, page: str) -> bytes:
        """Print a finished page to PDF in a hidden window: the same engine that shows it, so Arabic and charts match."""
        import webview

        with self.printing:
            token = secrets.token_urlsafe(24)
            host.pages[token] = page
            window = webview.create_window("PDF", url=f"{host.address}api/desktop/print/{token}", hidden=True)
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
                host.pages.pop(token, None)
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


def loop(program) -> None:
    """Hold a hidden window open: it makes the PDF files, and through it Windows says that the computer is shutting down."""
    import webview

    window = webview.create_window("FinPlatform", html="<p></p>", hidden=True)
    asked = kernel32.CreateEventW(None, True, False, QUIT)

    def leave():
        kernel32.WaitForSingleObject(asked, 0xFFFFFFFF)
        program.quitting.set()

    def started():
        threading.Thread(target=leave, daemon=True).start()
        threading.Thread(target=program.open, daemon=True).start()
        program.quitting.wait()
        window.destroy()

    webview.start(started, gui="edgechromium", private_mode=False, storage_path=str(program.folder / "window"))
