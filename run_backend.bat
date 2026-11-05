@echo off
title AutoScript Studio - Backend Server
cd /d "%~dp0"

REM Prefer local venv created for this machine; fall back to BBI-AI-Studio runtime
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" set "PYTHON_EXE=C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe"

set "PATH=%~dp0.venv\Scripts;C:\Users\DUNGLMAO\AppData\Local\Microsoft\WinGet\Links;C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\ffmpeg;C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python;%PATH%"
set "PYTHONPATH=%~dp0"

echo ========================================================
echo  AutoScript Studio - FastAPI Backend (Port 8001)
echo ========================================================
echo Using Python: %PYTHON_EXE%
echo Starting server...
"%PYTHON_EXE%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001 --reload
if not defined AUTOSCRIPT_NO_PAUSE pause
