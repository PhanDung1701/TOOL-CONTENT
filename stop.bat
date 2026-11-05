@echo off
title AutoScript Studio - Stop
cd /d "%~dp0"

echo Stopping AutoScript Studio (ports 8001 / 5173)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop.ps1"
echo Done.
timeout /t 2 /nobreak >nul
