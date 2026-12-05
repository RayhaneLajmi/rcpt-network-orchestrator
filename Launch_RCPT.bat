@echo off
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [RCPT] First-time setup: creating environment...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Python 3.11+ is not installed or not in PATH. Install from python.org first.
        pause
        exit /b 1
    )
)

REM (Re)install when the package is missing - also repairs a first-time install that was interrupted.
.venv\Scripts\python.exe -c "import rcpt.desktop, webview" 2>nul
if errorlevel 1 (
    echo [RCPT] Installing dependencies...
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -e ".[desktop]"
    if errorlevel 1 (
        echo [ERROR] Installing dependencies failed. Check your internet connection and run this file again.
        pause
        exit /b 1
    )
)

start "" ".venv\Scripts\pythonw.exe" -m rcpt.desktop
