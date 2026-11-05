@echo off
title AutoScript Studio - Frontend UI
cd /d "%~dp0frontend"

set "PATH=C:\Program Files\nodejs;%PATH%"

echo ========================================================
echo  AutoScript Studio - React + Vite Frontend (Port 5173)
echo ========================================================
echo Starting Vite dev server...
call npm run dev -- --host 127.0.0.1 --port 5173
if not defined AUTOSCRIPT_NO_PAUSE pause

