# PyInstaller recipe. Run from the repository root, on the system the program is for, after building the interface.
import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

MAC = sys.platform == "darwin"
datas = [("../frontend/dist", "web"), ("../backend/alembic", "alembic")]
binaries, hidden = [], collect_submodules("app") + collect_submodules("uvicorn")
for package in ("psycopg", "psycopg_binary", "alembic") + (() if MAC else ("webview",)):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h

a = Analysis(
    ["launcher.py"], pathex=["../backend", "."], datas=datas, binaries=binaries,
    hiddenimports=hidden + ["sqlalchemy.dialects.postgresql.psycopg", "logging.config"],
    excludes=["tkinter", "pytest", "windows" if MAC else "mac"],
)
exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name="FinPlatform", console=False,
    icon="icon.icns" if MAC else "icon.ico", version=None if MAC else "version.txt",
    target_arch=os.environ.get("TARGET_ARCH"),  # the Apple chip program is built on an Intel Mac
)
files = COLLECT(exe, a.binaries, a.datas, name="FinPlatform")
if MAC:
    BUNDLE(
        files, name="FinPlatform.app", icon="icon.icns", bundle_identifier="sa.finplatform.desktop",
        version=os.environ["VERSION"],
        # Without a window macOS would slow the program down while the browser is using it
        info_plist={"NSAppSleepDisabled": True, "LSMinimumSystemVersion": "13.0", "NSHighResolutionCapable": True},
    )
