@echo off
REM Builds dist\RCPT.exe (single file). Run from anywhere; needs Python and, to refresh the UI, Node.js.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv || (echo [ERROR] Python 3.11+ is required. & pause & exit /b 1)
)
.venv\Scripts\python.exe -m pip install -q -e ".[desktop,dev]" || (echo [ERROR] Installing build dependencies failed. & pause & exit /b 1)

where npm >nul 2>nul
if errorlevel 1 (
    echo [WARN] Node.js not found - packaging the UI already in src\rcpt\web\static without rebuilding it.
) else (
    echo [RCPT] Building the web UI...
    pushd frontend
    call npm ci --no-audit --no-fund || (popd & echo [ERROR] npm ci failed. & pause & exit /b 1)
    call npm run build || (popd & echo [ERROR] UI build failed. & pause & exit /b 1)
    popd
)

echo [RCPT] Packaging RCPT.exe...
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean rcpt.spec || (echo [ERROR] PyInstaller failed. & pause & exit /b 1)

echo.
echo [RCPT] Done: %~dp0dist\RCPT.exe
