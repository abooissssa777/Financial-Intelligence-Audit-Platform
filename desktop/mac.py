"""What the program asks of macOS: its private folder, one copy at a time, the Dock, and PDF files made by an installed browser."""

import fcntl
import logging
import secrets
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

PG = Path(sys.executable).parents[1] / "Resources" / "pgsql" / "bin"
HIDDEN = {}
log = logging.getLogger("desktop")
_held = []


def private_folder() -> Path:
    folder = Path.home() / "Library" / "Application Support" / "FinPlatform"
    folder.mkdir(parents=True, exist_ok=True)
    folder.chmod(0o700)
    return folder


def claim(folder: Path) -> bool:
    """Whether this is the only copy running for this account. The lock goes when the program ends, however it ends."""
    f = open(folder / "running.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    _held.append(f)
    return True


def open_browser(address: str) -> None:
    subprocess.run(["/usr/bin/open", address], check=False)


BROWSERS = ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium")


def browser() -> Path | None:
    """A browser that can print to a file by itself. Safari cannot, and then the page opens its print window instead."""
    for root in (Path("/Applications"), Path.home() / "Applications"):
        for name in BROWSERS:
            if (found := root / f"{name}.app" / "Contents" / "MacOS" / name).exists():
                return found
    return None


class Pdf:
    def __init__(self):
        self.printing = threading.Lock()

    def pdf(self, host, page: str) -> bytes:
        """The browser runs apart from the person's own: its own empty profile, no window, one page."""
        with self.printing, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
            token = secrets.token_urlsafe(24)
            host.pages[token] = page
            made = Path(place) / "report.pdf"
            try:
                subprocess.run(
                    [browser(), "--headless=new", f"--user-data-dir={place}/profile", "--no-first-run", "--disable-extensions",
                     "--use-mock-keychain", "--virtual-time-budget=10000", "--no-pdf-header-footer", f"--print-to-pdf={made}",
                     f"{host.address}api/desktop/print/{token}"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120, check=True,
                )  # fmt: skip
            finally:
                host.pages.pop(token, None)
            return made.read_bytes()


def loop(program) -> None:
    """An ordinary Dock application without windows: its icon opens the browser, and Quit stops everything in order."""
    import AppKit
    from PyObjCTools import AppHelper

    class Delegate(AppKit.NSObject):
        def applicationDidFinishLaunching_(self, _):
            threading.Thread(target=program.open, daemon=True).start()
            threading.Thread(target=wait, daemon=True).start()

        def applicationShouldHandleReopen_hasVisibleWindows_(self, app, _):
            program.show()
            return False

        def applicationWillTerminate_(self, _):
            program.close()

        def openPages_(self, _):
            program.show()

    app = AppKit.NSApplication.sharedApplication()

    def wait():
        program.quitting.wait()
        AppHelper.callAfter(app.terminate_, None)

    delegate = Delegate.alloc().init()
    app.setDelegate_(delegate)
    menu, item, inside = AppKit.NSMenu.alloc().init(), AppKit.NSMenuItem.alloc().init(), AppKit.NSMenu.alloc().init()
    inside.addItemWithTitle_action_keyEquivalent_("فتح في المتصفح", "openPages:", "o").setTarget_(delegate)
    inside.addItemWithTitle_action_keyEquivalent_("إغلاق البرنامج", "terminate:", "q")
    item.setSubmenu_(inside)
    menu.addItem_(item)
    app.setMainMenu_(menu)
    app.run()
