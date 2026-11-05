@echo off
title AutoScript Studio
cd /d "%~dp0"

REM One-window launcher (PowerShell 5.1+)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1"
if errorlevel 1 (
  echo.
  echo start.ps1 failed. Press any key to close.
  pause >nul
)
