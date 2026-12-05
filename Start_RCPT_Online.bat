@echo off
REM Double-click to put RCPT online with a temporary https link (shown, copied to the clipboard, saved to RCPT_LINK.txt).
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Deploy_QuickTunnel.ps1"
pause
