@echo off
title AutoScript Studio - Backend Server
cd /d "%~dp0"

set "PYTHON_EXE=C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python\python.exe"
set "PATH=C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\ffmpeg;C:\Users\pc\AppData\Local\BBI-AI-Studio\runtime\python;%PATH%"
set "PYTHONPATH=%~dp0"

echo ========================================================
echo  AutoScript Studio - FastAPI Backend (Port 8000)
echo ========================================================
echo Starting server...
"%PYTHON_EXE%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
pause

