@echo off
REM Runs RCPT as a web server on http://127.0.0.1:8470 (use --host 0.0.0.0 to serve your LAN; put TLS in front).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run Launch_RCPT.bat once first to create the environment.
    pause
    exit /b 1
)
.venv\Scripts\python.exe -m rcpt.web.server %*
