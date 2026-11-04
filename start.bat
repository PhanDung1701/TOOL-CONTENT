@echo off
title AutoScript Studio - Master Launcher
cd /d "%~dp0"

echo ========================================================
echo        WELCOME TO AUTOSCRIPT STUDIO PRO (WINDOWS 11)
echo ========================================================
echo.
echo [1/2] Launching Backend Server on http://127.0.0.1:8000...
start "AutoScript Backend" cmd /c "run_backend.bat"

echo [2/2] Launching Frontend Interface on http://127.0.0.1:5173...
start "AutoScript Frontend" cmd /c "run_frontend.bat"

echo.
echo Waiting for servers to initialize...
timeout /t 3 /nobreak >nul

echo Opening browser...
start http://127.0.0.1:5173

echo.
echo AutoScript Studio is running!
echo Keep the backend and frontend terminal windows open.
echo.
pause

