# -*- mode: python ; coding: utf-8 -*-
# Builds dist\RCPT.exe: the RCPT desktop app (React UI + FastAPI on 127.0.0.1, in a native WebView2 window).
# Build with build_exe.bat (rebuilds the React UI first), or: .venv\Scripts\pyinstaller --noconfirm --clean rcpt.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hiddenimports = (
    # services/adapters are imported lazily by name; the legacy PySide6 UI (rcpt.ui, rcpt.app) is not shipped
    collect_submodules("rcpt", filter=lambda m: not m.startswith(("rcpt.ui", "rcpt.app")))
    + collect_submodules("uvicorn")        # protocol/loop implementations are chosen at runtime
    + collect_submodules("webview", filter=lambda m: ".android" not in m)  # backends (Edge WebView2 on Windows)
    + [
        "sqlalchemy.sql.default_comparator",
        "sqlalchemy.dialects.sqlite",
        "paramiko",
        "jinja2",
        "cryptography",
        "serial.tools.list_ports",
        "clr",                             # pythonnet, used by pywebview's WebView2 backend
    ]
)

datas = (
    [("src/rcpt/web/static", "rcpt/web/static")]   # the built React app
    + collect_data_files("rcpt", excludes=["**/__pycache__/**"])
    + collect_data_files("webview")
)

a = Analysis(
    ["src/rcpt/desktop.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=["pyi_rth_cryptography.py"],
    excludes=["PySide6", "shiboken6", "tkinter", "pytest", "PyInstaller", "rcpt.ui", "rcpt.app"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="RCPT",
    icon="assets/rcpt.ico",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,            # GUI app: errors go to ~/.rcpt/desktop.log and a message box
    disable_windowed_traceback=False,
    runtime_tmpdir=None,
)
