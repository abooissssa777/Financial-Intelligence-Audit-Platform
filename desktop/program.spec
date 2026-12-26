# PyInstaller recipe. Run from the repository root on Windows after building the interface.
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas = [("../frontend/dist", "web"), ("../backend/alembic", "alembic")]
binaries, hidden = [], collect_submodules("app") + collect_submodules("uvicorn")
for package in ("psycopg", "psycopg_binary", "webview", "alembic"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h

a = Analysis(
    ["launcher.py"], pathex=["../backend"], datas=datas, binaries=binaries,
    hiddenimports=hidden + ["sqlalchemy.dialects.postgresql.psycopg", "logging.config"],
    excludes=["tkinter", "pytest"],
)
exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name="FinPlatform", console=False, icon="icon.ico",
    version="version.txt",
)
COLLECT(exe, a.binaries, a.datas, name="FinPlatform")
